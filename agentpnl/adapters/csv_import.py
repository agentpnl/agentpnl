"""CSV/JSON import adapter — universal fallback for any data source."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from .base import BaseAdapter, NormalizedAgent, NormalizedRun


class CSVAdapter(BaseAdapter):
    """Import agent run data from CSV or JSON files.

    Expected CSV columns (minimum):
        run_id, agent_name, started_at, model, prompt_tokens, completion_tokens, status

    Optional columns:
        agent_type, ended_at, latency_ms, error_type, total_tokens
    """

    source_platform = "csv"

    def __init__(self, file_path: str | Path):
        self.file_path = Path(file_path)
        self._data: list[dict] | None = None

    def _load(self) -> list[dict]:
        """Load and parse the file."""
        if self._data is not None:
            return self._data

        if not self.file_path.exists():
            raise FileNotFoundError(f"Import file not found: {self.file_path}")

        suffix = self.file_path.suffix.lower()

        if suffix == ".json":
            with open(self.file_path) as f:
                raw = json.load(f)
                self._data = raw if isinstance(raw, list) else raw.get("data", raw.get("runs", []))
        elif suffix in (".csv", ".tsv"):
            delimiter = "\t" if suffix == ".tsv" else ","
            with open(self.file_path, newline="") as f:
                reader = csv.DictReader(f, delimiter=delimiter)
                self._data = list(reader)
        else:
            raise ValueError(f"Unsupported file format: {suffix}. Use .csv, .tsv, or .json")

        return self._data

    def test_connection(self) -> bool:
        try:
            self._load()
            return True
        except Exception:
            return False

    def fetch_agents(self) -> list[NormalizedAgent]:
        data = self._load()
        agents: dict[str, NormalizedAgent] = {}

        for row in data:
            name = row.get("agent_name", row.get("agent", "unnamed"))
            agent_id = f"csv:{name}"

            if agent_id not in agents:
                agents[agent_id] = NormalizedAgent(
                    agent_id=agent_id,
                    agent_name=name,
                    agent_type=row.get("agent_type", "default"),
                    source_platform="csv",
                    first_seen=row.get("started_at", ""),
                    last_seen=row.get("started_at", ""),
                )
            else:
                ts = row.get("started_at", "")
                if ts > agents[agent_id].last_seen:
                    agents[agent_id].last_seen = ts

        return list(agents.values())

    def fetch_runs(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[NormalizedRun]:
        data = self._load()
        runs = []

        for i, row in enumerate(data):
            started = row.get("started_at", "")

            # Basic date filtering
            if since and started and started < since.isoformat():
                continue
            if until and started and started > until.isoformat():
                continue

            prompt_tokens = int(row.get("prompt_tokens", 0) or 0)
            completion_tokens = int(row.get("completion_tokens", 0) or 0)
            total = int(row.get("total_tokens", 0) or 0)

            run = NormalizedRun(
                run_id=row.get("run_id", f"csv-{i}"),
                agent_id=f"csv:{row.get('agent_name', row.get('agent', 'unnamed'))}",
                started_at=started,
                ended_at=row.get("ended_at"),
                status=row.get("status", "success"),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total if total else prompt_tokens + completion_tokens,
                model=row.get("model", ""),
                latency_ms=int(row.get("latency_ms", 0) or 0),
                error_type=row.get("error_type"),
                source_trace_id=row.get("trace_id", ""),
            )
            runs.append(run)

        return runs
