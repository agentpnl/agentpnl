"""Helicone adapter — ingests agent run data via the Helicone API.

Helicone is a proxy-based observability tool that logs LLM requests.
It doesn't have a native "agent" concept, so we infer agents from
Helicone properties (custom headers) or session groupings.

Setup:
  1. Get your Helicone API key from helicone.ai/dashboard
  2. Run: agentpnl ingest --source helicone --helicone-api-key YOUR_KEY
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from agentpnl.adapters.base import AgentData, BaseAdapter, RunData


class HeliconeAdapter(BaseAdapter):
    """Fetch agent run data from the Helicone API.

    Helicone identifies agents via custom properties set as request headers:
      Helicone-Property-Agent: "my-support-agent"
      Helicone-Property-AgentType: "customer-support"

    If no agent property is set, runs are grouped by model as a fallback.
    """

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

    def test_connection(self) -> bool:
        """Verify API key works by fetching a single request."""
        try:
            resp = self.client.post(
                "/request/query",
                json={
                    "limit": 1,
                    "offset": 0,
                    "filter": {},
                },
            )
            return resp.status_code == 200
        except Exception:
            return False

    def _fetch_requests(
        self,
        limit: int = 1000,
        offset: int = 0,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch request logs from Helicone with pagination."""
        filter_obj: dict[str, Any] = {}
        if start_date:
            filter_obj["request_created_at"] = {
                "gte": start_date,
            }
        if end_date:
            if "request_created_at" not in filter_obj:
                filter_obj["request_created_at"] = {}
            filter_obj["request_created_at"]["lte"] = end_date

        all_requests: list[dict[str, Any]] = []
        current_offset = offset

        while True:
            resp = self.client.post(
                "/request/query",
                json={
                    "limit": min(limit, 100),
                    "offset": current_offset,
                    "filter": filter_obj,
                    "sort": {"request_created_at": "desc"},
                },
            )
            resp.raise_for_status()
            data = resp.json()

            requests = data.get("data", [])
            if not requests:
                break

            all_requests.extend(requests)
            current_offset += len(requests)

            if len(all_requests) >= limit or len(requests) < 100:
                break

        return all_requests[:limit]

    def _extract_agent_id(self, request: dict[str, Any]) -> str:
        """Extract agent identifier from Helicone properties or fall back to model."""
        properties = request.get("properties", {}) or {}

        # Check for explicit agent property
        agent = properties.get(self.agent_property)
        if agent:
            return str(agent)

        # Check for session-based grouping
        session_id = properties.get("Helicone-Session-Id")
        if session_id:
            return f"session-{session_id}"

        # Fall back to model name as agent grouping
        model = request.get("model", "unknown")
        return f"model-{model}"

    def _extract_agent_type(self, request: dict[str, Any]) -> str:
        """Extract agent type from properties or default."""
        properties = request.get("properties", {}) or {}
        return str(properties.get(self.agent_type_property, "default"))

    def fetch_agents(self) -> list[AgentData]:
        """Discover unique agents from request properties."""
        requests = self._fetch_requests(limit=5000)

        agents_map: dict[str, dict[str, Any]] = {}

        for req in requests:
            agent_id = self._extract_agent_id(req)
            if agent_id not in agents_map:
                agents_map[agent_id] = {
                    "agent_id": agent_id,
                    "agent_name": agent_id,
                    "agent_type": self._extract_agent_type(req),
                    "first_seen": req.get("request_created_at", ""),
                    "last_seen": req.get("request_created_at", ""),
                }
            else:
                # Update last_seen
                created = req.get("request_created_at", "")
                if created > agents_map[agent_id]["last_seen"]:
                    agents_map[agent_id]["last_seen"] = created
                if created < agents_map[agent_id]["first_seen"]:
                    agents_map[agent_id]["first_seen"] = created

        return [
            AgentData(
                agent_id=a["agent_id"],
                agent_name=a["agent_name"],
                agent_type=a["agent_type"],
                cost_center="general",
                source_platform="helicone",
                first_seen=a["first_seen"],
                last_seen=a["last_seen"],
            )
            for a in agents_map.values()
        ]

    def fetch_runs(self) -> list[RunData]:
        """Convert Helicone request logs into AgentPnL runs."""
        requests = self._fetch_requests(limit=10000)

        runs: list[RunData] = []

        for req in requests:
            request_id = req.get("request_id", "")
            agent_id = self._extract_agent_id(req)

            # Extract token usage
            usage = req.get("usage", {}) or {}
            prompt_tokens = usage.get("prompt_tokens", 0) or 0
            completion_tokens = usage.get("completion_tokens", 0) or 0
            total_tokens = usage.get("total_tokens", prompt_tokens + completion_tokens)

            # Determine status
            status_code = req.get("response_status", 200)
            status = "success" if 200 <= status_code < 400 else "error"
            error_type = None
            if status == "error":
                error_type = f"http_{status_code}"

            # Timestamps
            started_at = req.get("request_created_at", "")
            ended_at = req.get("response_created_at", started_at)

            # Latency
            latency_ms = req.get("latency_ms", 0) or req.get("delay_ms", 0) or 0

            runs.append(RunData(
                run_id=request_id,
                agent_id=agent_id,
                started_at=started_at,
                ended_at=ended_at,
                status=status,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                model=req.get("model", "unknown"),
                latency_ms=int(latency_ms),
                error_type=error_type,
                source_trace_id=request_id,
            ))

        return runs

    def close(self) -> None:
        """Close the HTTP client."""
        self.client.close()
