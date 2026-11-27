"""Langfuse adapter — ingests traces and generations from the Langfuse API."""

from __future__ import annotations

from datetime import datetime

import httpx

from .base import BaseAdapter, NormalizedAgent, NormalizedRun


class LangfuseAdapter(BaseAdapter):
    """Fetches agent run data from the Langfuse observability platform.

    Requires a Langfuse public key and secret key, plus the host URL
    (defaults to Langfuse Cloud).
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

    def test_connection(self) -> bool:
        """Verify Langfuse credentials by hitting the health endpoint."""
        try:
            resp = self.client.get("/health")
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def fetch_agents(self) -> list[NormalizedAgent]:
        """Derive agents from unique trace names in Langfuse."""
        agents: dict[str, NormalizedAgent] = {}
        page = 1

        while True:
            resp = self.client.get("/traces", params={"page": page, "limit": 100})
            resp.raise_for_status()
            data = resp.json()
            traces = data.get("data", [])

            if not traces:
                break

            for trace in traces:
                name = trace.get("name", "unnamed-agent")
                agent_id = f"langfuse:{name}"

                if agent_id not in agents:
                    agents[agent_id] = NormalizedAgent(
                        agent_id=agent_id,
                        agent_name=name,
                        agent_type=trace.get("tags", ["default"])[0] if trace.get("tags") else "default",
                        source_platform="langfuse",
                        first_seen=trace.get("timestamp", ""),
                        last_seen=trace.get("timestamp", ""),
                        metadata=trace.get("metadata", {}),
                    )
                else:
                    # Update last_seen
                    ts = trace.get("timestamp", "")
                    if ts > agents[agent_id].last_seen:
                        agents[agent_id].last_seen = ts

            page += 1
            if page > data.get("meta", {}).get("totalPages", 1):
                break

        return list(agents.values())

    def fetch_runs(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[NormalizedRun]:
        """Fetch generations (LLM calls) from Langfuse as normalized runs."""
        runs: list[NormalizedRun] = []
        page = 1

        while True:
            params: dict = {"page": page, "limit": 100}
            if since:
                params["fromTimestamp"] = since.isoformat()
            if until:
                params["toTimestamp"] = until.isoformat()

            resp = self.client.get("/generations", params=params)
            resp.raise_for_status()
            data = resp.json()
            generations = data.get("data", [])

            if not generations:
                break

            for gen in generations:
                trace_name = gen.get("traceName", "unnamed-agent")
                usage = gen.get("usage", {}) or {}

                run = NormalizedRun(
                    run_id=gen.get("id", ""),
                    agent_id=f"langfuse:{trace_name}",
                    started_at=gen.get("startTime", ""),
                    ended_at=gen.get("endTime"),
                    status="error" if gen.get("statusMessage") else "success",
                    prompt_tokens=usage.get("promptTokens", 0) or 0,
                    completion_tokens=usage.get("completionTokens", 0) or 0,
                    total_tokens=usage.get("totalTokens", 0) or 0,
                    model=gen.get("model", ""),
                    latency_ms=int(gen.get("latency", 0) * 1000) if gen.get("latency") else 0,
                    error_type=gen.get("statusMessage") if gen.get("statusMessage") else None,
                    source_trace_id=gen.get("traceId", ""),
                    metadata=gen.get("metadata", {}),
                )
                runs.append(run)

            page += 1
            if page > data.get("meta", {}).get("totalPages", 1):
                break

        return runs

    def close(self):
        self.client.close()
