"""Tests for data source adapters."""

import csv
import json
import tempfile
from pathlib import Path

import pytest

from agentpnl.adapters.csv_import import CSVAdapter


class TestCSVAdapter:
    def _write_csv(self, rows: list[dict]) -> Path:
        tmp = tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False, newline="")
        writer = csv.DictWriter(tmp, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
        tmp.close()
        return Path(tmp.name)

    def _write_json(self, data: list[dict]) -> Path:
        tmp = tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False)
        json.dump(data, tmp)
        tmp.close()
        return Path(tmp.name)

    def test_csv_import_agents(self):
        path = self._write_csv([
            {"run_id": "1", "agent_name": "bot-a", "started_at": "2026-11-01T10:00:00",
             "model": "gpt-4o", "prompt_tokens": "100", "completion_tokens": "50", "status": "success"},
            {"run_id": "2", "agent_name": "bot-a", "started_at": "2026-11-02T10:00:00",
             "model": "gpt-4o", "prompt_tokens": "200", "completion_tokens": "100", "status": "success"},
            {"run_id": "3", "agent_name": "bot-b", "started_at": "2026-11-01T12:00:00",
             "model": "claude-sonnet-4", "prompt_tokens": "300", "completion_tokens": "150", "status": "error"},
        ])

        adapter = CSVAdapter(path)
        assert adapter.test_connection()

        agents = adapter.fetch_agents()
        assert len(agents) == 2
        names = {a.agent_name for a in agents}
        assert names == {"bot-a", "bot-b"}

        path.unlink()

    def test_csv_import_runs(self):
        path = self._write_csv([
            {"run_id": "1", "agent_name": "bot-a", "started_at": "2026-11-01T10:00:00",
             "model": "gpt-4o", "prompt_tokens": "100", "completion_tokens": "50", "status": "success"},
            {"run_id": "2", "agent_name": "bot-a", "started_at": "2026-11-02T10:00:00",
             "model": "gpt-4o", "prompt_tokens": "200", "completion_tokens": "100", "status": "success"},
        ])

        adapter = CSVAdapter(path)
        runs = adapter.fetch_runs()
        assert len(runs) == 2
        assert runs[0].prompt_tokens == 100
        assert runs[0].total_tokens == 150  # auto-summed
        assert runs[1].completion_tokens == 100

        path.unlink()

    def test_json_import(self):
        path = self._write_json([
            {"run_id": "1", "agent_name": "bot-a", "started_at": "2026-11-01T10:00:00",
             "model": "gpt-4o", "prompt_tokens": 500, "completion_tokens": 200, "status": "success"},
        ])

        adapter = CSVAdapter(path)
        assert adapter.test_connection()

        runs = adapter.fetch_runs()
        assert len(runs) == 1
        assert runs[0].prompt_tokens == 500

        path.unlink()

    def test_missing_file(self):
        adapter = CSVAdapter("/nonexistent/file.csv")
        assert not adapter.test_connection()


class TestModelPricing:
    def test_known_model_cost(self):
        from agentpnl.models.pricing import get_model_cost
        # gpt-4o: input $2.50/1M, output $10.00/1M
        cost = get_model_cost("gpt-4o", input_tokens=1000, output_tokens=500)
        expected = (1000 / 1_000_000 * 2.50) + (500 / 1_000_000 * 10.00)
        assert cost == pytest.approx(expected)

    def test_unknown_model(self):
        from agentpnl.models.pricing import get_model_cost
        assert get_model_cost("unknown-model-xyz", 100, 100) is None

    def test_partial_match(self):
        from agentpnl.models.pricing import get_model_cost
        # "gpt-4o-2024-08-06" should match "gpt-4o"
        cost = get_model_cost("gpt-4o-2024-08-06", 1000, 500)
        assert cost is not None
