"""Langfuse adapter — ingests generations from the Langfuse observations API (v2)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx

from .base import AdapterError, BaseAdapter, NormalizedAgent, NormalizedRun

OBSERVATIONS_PATH = "/v2/observations"
PAGE_SIZE = 1000
FIELDS = "core,basic,model,usage,metrics,trace_context"
# Lower bound used when the caller gives none. Langfuse asks for both bounds on every request.
EARLIEST = datetime(2020, 1, 1, tzinfo=timezone.utc)
UNNAMED_AGENT = "unnamed-agent"


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _agent_name(observation: dict) -> str:
    return observation.get("traceName") or UNNAMED_AGENT


def _token_counts(usage: dict) -> tuple[int, int, int]:
    """Collapse Langfuse usage types into (prompt, completion, total).

    Cached tokens arrive under their own keys (e.g. ``cache_read_input_tokens``), so every
    key naming input or output is summed.
    """
    prompt = sum(v or 0 for k, v in usage.items() if "input" in k)
    completion = sum(v or 0 for k, v in usage.items() if "output" in k)
    return prompt, completion, usage.get("total") or prompt + completion


class LangfuseAdapter(BaseAdapter):
    """Fetches agent run data from the Langfuse observability platform.

    Requires a Langfuse public key and secret key, plus the host URL
    (defaults to Langfuse Cloud). Self-hosted servers must run Langfuse v4 or
    later, which is where the v2 observations API is available.
    """

    source_platform = "langfuse"

    def __init__(
        self,
        public_key: str,
        secret_key: str,
        host: str = "https://cloud.langfuse.com",
    ):
        self.public_key = public_key
        self.secret_key = secret_key
        self.host = host.rstrip("/")
        self.client = httpx.Client(
            base_url=f"{self.host}/api/public",
            auth=(public_key, secret_key),
            timeout=30.0,
        )
        self._all_generations: list[dict] | None = None

    def _get(self, params: dict) -> httpx.Response:
        resp = self.client.get(OBSERVATIONS_PATH, params=params)
        if resp.status_code == 404:
            raise AdapterError(
                f"{self.host} does not offer the Langfuse v2 observations API. "
                "Self-hosted Langfuse must be v4 or later."
            )
        return resp

    def test_connection(self) -> bool:
        """Verify the credentials against the endpoint that ingestion reads from."""
        now = datetime.now(timezone.utc)
        params = {
            "limit": 1,
            "fromStartTime": _timestamp(now - timedelta(days=1)),
            "toStartTime": _timestamp(now),
        }
        try:
            resp = self._get(params)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def _fetch_generations(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[dict]:
        """Fetch every generation (LLM call) that started in [since, until)."""
        params = {
            "type": "GENERATION",
            "fields": FIELDS,
            "fromStartTime": _timestamp(since or EARLIEST),
            "toStartTime": _timestamp(until or datetime.now(timezone.utc)),
            "limit": PAGE_SIZE,
        }
        generations: list[dict] = []

        while True:
            resp = self._get(params)
            resp.raise_for_status()
            body = resp.json()
            generations.extend(body.get("data") or [])

            # A page can be empty and still have a cursor, so only the cursor ends the loop.
            cursor = (body.get("meta") or {}).get("cursor")
            if not cursor:
                return generations
            params["cursor"] = cursor

    def _generations(self) -> list[dict]:
        """All generations, fetched once so agents and runs come from the same rows."""
        if self._all_generations is None:
            self._all_generations = self._fetch_generations()
        return self._all_generations

    def fetch_agents(self) -> list[NormalizedAgent]:
        """Derive agents from the unique trace names of all generations."""
        agents: dict[str, NormalizedAgent] = {}

        for gen in self._generations():
            name = _agent_name(gen)
            started = gen.get("startTime") or ""
            tags = gen.get("tags") or []
            agent = agents.get(name)

            if agent is None:
                agent = agents[name] = NormalizedAgent(
                    agent_id=f"langfuse:{name}",
                    agent_name=name,
                    source_platform="langfuse",
                    first_seen=started,
                    last_seen=started,
                )
            agent.first_seen = min(agent.first_seen, started)
            agent.last_seen = max(agent.last_seen, started)
            if agent.agent_type == "default" and tags:
                agent.agent_type = tags[0]

        return list(agents.values())

    def fetch_runs(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[NormalizedRun]:
        """Fetch generations (LLM calls) from Langfuse as normalized runs."""
        if since or until:
            generations = self._fetch_generations(since, until)
        else:
            generations = self._generations()

        runs: list[NormalizedRun] = []
        for gen in generations:
            prompt, completion, total = _token_counts(gen.get("usageDetails") or {})
            failed = gen.get("level") == "ERROR"

            runs.append(NormalizedRun(
                run_id=gen["id"],
                agent_id=f"langfuse:{_agent_name(gen)}",
                started_at=gen.get("startTime") or "",
                ended_at=gen.get("endTime"),
                status="error" if failed else "success",
                prompt_tokens=prompt,
                completion_tokens=completion,
                total_tokens=total,
                model=gen.get("model") or "",
                latency_ms=int((gen.get("latency") or 0) * 1000),
                error_type=(gen.get("statusMessage") or "error") if failed else None,
                source_trace_id=gen.get("traceId") or "",
            ))

        return runs

    def close(self):
        self.client.close()
