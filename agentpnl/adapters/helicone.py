"""Helicone adapter — ingests agent run data via the Helicone API.

Helicone is a proxy-based observability tool that logs LLM requests.
It doesn't have a native "agent" concept, so we infer agents from
Helicone properties (custom headers) or session groupings.

Setup:
  1. Get your Helicone API key from helicone.ai/dashboard
  2. Run: agentpnl ingest --source helicone --helicone-api-key YOUR_KEY
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from .base import AdapterError, BaseAdapter, NormalizedAgent, NormalizedRun

QUERY_PATH = "/request/query-clickhouse"
PAGE_SIZE = 100


def _created_at(operator: str, value: datetime) -> dict[str, Any]:
    timestamp = value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return {"request_response_rmt": {"request_created_at": {operator: timestamp}}}


def _properties(request: dict[str, Any]) -> dict[str, Any]:
    return request.get("request_properties") or request.get("properties") or {}


def _model(request: dict[str, Any]) -> str:
    return (
        request.get("model_override")
        or request.get("response_model")
        or request.get("request_model")
        or ""
    )


class HeliconeAdapter(BaseAdapter):
    """Fetch agent run data from the Helicone API.

    Helicone identifies agents via custom properties set as request headers:
      Helicone-Property-Agent: "my-support-agent"
      Helicone-Property-AgentType: "customer-support"

    If no agent property is set, runs are grouped by model as a fallback.
    """

    source_platform = "helicone"

    BASE_URL = "https://api.helicone.ai/v1"

    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        agent_property: str = "Agent",
        agent_type_property: str = "AgentType",
    ):
        self.api_key = api_key
        self.base_url = base_url or self.BASE_URL
        self.agent_property = agent_property
        self.agent_type_property = agent_type_property
        self.client = httpx.Client(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )
        self._all_requests: list[dict[str, Any]] | None = None

    def test_connection(self) -> bool:
        """Verify API key works by fetching a single request."""
        try:
            resp = self.client.post(QUERY_PATH, json={"filter": "all", "limit": 1, "offset": 0})
            return resp.status_code == 200 and not resp.json().get("error")
        except (httpx.HTTPError, ValueError):
            return False

    def _fetch_requests(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch every request log created in [since, until]."""
        # Oldest first with a fixed end, so requests logged mid-fetch can't shift the pages.
        filter_obj = _created_at("lte", until or datetime.now(timezone.utc))
        if since:
            filter_obj = {
                "left": _created_at("gte", since),
                "operator": "and",
                "right": filter_obj,
            }

        requests: list[dict[str, Any]] = []
        while True:
            resp = self.client.post(
                QUERY_PATH,
                json={
                    "filter": filter_obj,
                    "sort": {"created_at": "asc"},
                    "limit": PAGE_SIZE,
                    "offset": len(requests),
                },
            )
            resp.raise_for_status()
            body = resp.json()
            if body.get("error"):
                raise AdapterError(f"Helicone rejected the query: {body['error']}")

            page = body.get("data") or []
            if not page:
                return requests
            requests.extend(page)

    def _requests(self) -> list[dict[str, Any]]:
        """All requests, fetched once so agents and runs come from the same rows."""
        if self._all_requests is None:
            self._all_requests = self._fetch_requests()
        return self._all_requests

    def _agent_name(self, request: dict[str, Any]) -> str:
        """Extract agent name from Helicone properties or fall back to session, then model."""
        properties = _properties(request)

        agent = properties.get(self.agent_property)
        if agent:
            return str(agent)

        session_id = properties.get("Helicone-Session-Id")
        if session_id:
            return f"session-{session_id}"

        return f"model-{_model(request) or 'unknown'}"

    def fetch_agents(self) -> list[NormalizedAgent]:
        """Discover unique agents from request properties."""
        agents: dict[str, NormalizedAgent] = {}

        for req in self._requests():
            name = self._agent_name(req)
            created = req.get("request_created_at") or ""
            agent_type = _properties(req).get(self.agent_type_property)
            agent = agents.get(name)

            if agent is None:
                agent = agents[name] = NormalizedAgent(
                    agent_id=f"helicone:{name}",
                    agent_name=name,
                    source_platform="helicone",
                    first_seen=created,
                    last_seen=created,
                )
            agent.first_seen = min(agent.first_seen, created)
            agent.last_seen = max(agent.last_seen, created)
            if agent.agent_type == "default" and agent_type:
                agent.agent_type = str(agent_type)

        return list(agents.values())

    def fetch_runs(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[NormalizedRun]:
        """Convert Helicone request logs into AgentPnL runs."""
        requests = self._fetch_requests(since, until) if since or until else self._requests()

        runs: list[NormalizedRun] = []
        for req in requests:
            status_code = req.get("response_status")
            if status_code is None:
                error_type = "no_response"
            elif 200 <= status_code < 400:
                error_type = None
            else:
                error_type = f"http_{status_code}"

            runs.append(NormalizedRun(
                run_id=req["request_id"],
                agent_id=f"helicone:{self._agent_name(req)}",
                started_at=req.get("request_created_at") or "",
                ended_at=req.get("response_created_at"),
                status="error" if error_type else "success",
                prompt_tokens=req.get("prompt_tokens") or 0,
                completion_tokens=req.get("completion_tokens") or 0,
                total_tokens=req.get("total_tokens") or 0,
                model=_model(req),
                latency_ms=int(req.get("delay_ms") or 0),
                error_type=error_type,
                source_trace_id=req["request_id"],
            ))

        return runs

    def close(self) -> None:
        """Close the HTTP client."""
        self.client.close()
