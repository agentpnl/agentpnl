"""Tests for the Langfuse and Helicone adapters against mocked API responses."""

import json
from datetime import datetime, timezone

import httpx
import pytest
from click.testing import CliRunner

from agentpnl.adapters.base import AdapterError
from agentpnl.adapters.helicone import HeliconeAdapter
from agentpnl.adapters.langfuse import LangfuseAdapter
from agentpnl.cli import cli
from agentpnl.models.database import Database

SINCE = datetime(2026, 12, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 12, 2, tzinfo=timezone.utc)


def mock_api(adapter, handler):
    """Route an adapter's requests to handler, keeping its base URL, auth and headers."""
    requests = []

    def record(request):
        requests.append(request)
        return handler(request)

    adapter.client = httpx.Client(
        base_url=adapter.client.base_url,
        auth=adapter.client.auth,
        headers=adapter.client.headers,
        transport=httpx.MockTransport(record),
    )
    return requests


def generation(**overrides):
    return {
        "id": "gen-1",
        "traceId": "trace-1",
        "traceName": "support-bot",
        "tags": ["customer-support"],
        "startTime": "2026-12-01T10:00:00.000Z",
        "endTime": "2026-12-01T10:00:02.500Z",
        "level": "DEFAULT",
        "statusMessage": None,
        "model": "claude-opus-5-6",
        "usageDetails": {"input": 1000, "output": 200, "total": 1200},
        "latency": 2.5,
        **overrides,
    }


class TestLangfuseAdapter:
    @pytest.fixture
    def adapter(self):
        adapter = LangfuseAdapter("pk-test", "sk-test")
        yield adapter
        adapter.close()

    def serve(self, adapter, *pages):
        """Serve pages of observations in order, linked by cursors."""

        def handler(request):
            page = int(request.url.params.get("cursor", 0))
            meta = {"cursor": str(page + 1)} if page + 1 < len(pages) else {}
            return httpx.Response(200, json={"data": pages[page], "meta": meta})

        return mock_api(adapter, handler)

    def test_run_fields(self, adapter):
        self.serve(adapter, [generation()])
        run = adapter.fetch_runs()[0]
        assert run.run_id == "gen-1"
        assert run.agent_id == "langfuse:support-bot"
        assert run.model == "claude-opus-5-6"
        assert (run.prompt_tokens, run.completion_tokens, run.total_tokens) == (1000, 200, 1200)
        assert run.latency_ms == 2500
        assert run.status == "success"
        assert run.source_trace_id == "trace-1"

    def test_request_uses_v2_with_both_time_bounds(self, adapter):
        requests = self.serve(adapter, [generation()])
        adapter.fetch_runs(since=SINCE, until=UNTIL)
        url = requests[0].url
        assert url.path == "/api/public/v2/observations"
        assert url.params["type"] == "GENERATION"
        assert url.params["fromStartTime"] == "2026-12-01T00:00:00.000000Z"
        assert url.params["toStartTime"] == "2026-12-02T00:00:00.000000Z"

    def test_follows_cursor_past_an_empty_page(self, adapter):
        self.serve(adapter, [generation(id="a")], [], [generation(id="b")])
        assert [r.run_id for r in adapter.fetch_runs()] == ["a", "b"]

    def test_cached_tokens_count_as_input(self, adapter):
        usage = {"input": 100, "cache_read_input_tokens": 900, "output": 50, "total": 1050}
        self.serve(adapter, [generation(usageDetails=usage)])
        run = adapter.fetch_runs()[0]
        assert (run.prompt_tokens, run.completion_tokens) == (1000, 50)

    def test_only_error_level_is_a_failed_run(self, adapter):
        self.serve(adapter, [
            generation(id="a", level="ERROR", statusMessage="timeout"),
            generation(id="b", level="DEFAULT", statusMessage="finished"),
        ])
        failed, ok = adapter.fetch_runs()
        assert (failed.status, failed.error_type) == ("error", "timeout")
        assert (ok.status, ok.error_type) == ("success", None)

    def test_sparse_generation(self, adapter):
        self.serve(adapter, [{"id": "a", "startTime": "2026-12-01T10:00:00Z", "traceName": None}])
        assert adapter.fetch_agents()[0].agent_name == "unnamed-agent"
        run = adapter.fetch_runs()[0]
        assert run.agent_id == "langfuse:unnamed-agent"
        assert run.total_tokens == 0

    def test_agents_and_runs_share_one_fetch(self, adapter):
        requests = self.serve(adapter, [
            generation(id="b", startTime="2026-12-03T00:00:00Z", tags=[]),
            generation(id="a", startTime="2026-12-01T00:00:00Z"),
        ])
        agents = adapter.fetch_agents()
        adapter.fetch_runs()
        assert len(requests) == 1
        assert len(agents) == 1
        assert agents[0].agent_type == "customer-support"
        assert agents[0].first_seen == "2026-12-01T00:00:00Z"
        assert agents[0].last_seen == "2026-12-03T00:00:00Z"

    def test_bad_credentials_fail_the_connection_test(self, adapter):
        mock_api(adapter, lambda request: httpx.Response(401))
        assert not adapter.test_connection()

    def test_old_server_gets_a_clear_error(self, adapter):
        mock_api(adapter, lambda request: httpx.Response(404))
        with pytest.raises(AdapterError, match="v4 or later"):
            adapter.test_connection()


def helicone_row(**overrides):
    return {
        "request_id": "req-1",
        "request_created_at": "2026-12-01T10:00:00.000Z",
        "response_created_at": "2026-12-01T10:00:01.500Z",
        "response_status": 200,
        "request_model": "gpt-6.2-sol",
        "response_model": "gpt-6.2-sol",
        "model_override": None,
        "prompt_tokens": 1000,
        "completion_tokens": 200,
        "total_tokens": 1200,
        "delay_ms": 1500,
        "request_properties": {"Agent": "support-bot", "AgentType": "customer-support"},
        **overrides,
    }


class TestHeliconeAdapter:
    @pytest.fixture
    def adapter(self):
        adapter = HeliconeAdapter("test-key")
        yield adapter
        adapter.close()

    def serve(self, adapter, rows):
        def handler(request):
            body = json.loads(request.content)
            page = rows[body["offset"]:body["offset"] + body["limit"]]
            return httpx.Response(200, json={"data": page, "error": None})

        return mock_api(adapter, handler)

    def test_agent_and_run_fields(self, adapter):
        self.serve(adapter, [helicone_row()])
        agent = adapter.fetch_agents()[0]
        run = adapter.fetch_runs()[0]
        assert agent.agent_name == "support-bot"
        assert agent.agent_type == "customer-support"
        assert run.agent_id == agent.agent_id == "helicone:support-bot"
        assert run.model == "gpt-6.2-sol"
        assert (run.prompt_tokens, run.completion_tokens, run.total_tokens) == (1000, 200, 1200)
        assert run.latency_ms == 1500
        assert run.status == "success"

    def test_request_filter_and_sort(self, adapter):
        requests = self.serve(adapter, [])
        adapter.fetch_runs(since=SINCE, until=UNTIL)
        assert requests[0].url.path == "/v1/request/query-clickhouse"
        body = json.loads(requests[0].content)
        assert body["sort"] == {"created_at": "asc"}
        assert body["filter"] == {
            "left": {"request_response_rmt": {
                "request_created_at": {"gte": "2026-12-01T00:00:00.000000Z"}}},
            "operator": "and",
            "right": {"request_response_rmt": {
                "request_created_at": {"lte": "2026-12-02T00:00:00.000000Z"}}},
        }

    def test_reads_every_page(self, adapter):
        self.serve(adapter, [helicone_row(request_id=f"req-{i}") for i in range(250)])
        assert len({r.run_id for r in adapter.fetch_runs()}) == 250

    def test_agent_falls_back_to_session_then_model(self, adapter):
        self.serve(adapter, [
            helicone_row(request_properties={"Helicone-Session-Id": "42"}),
            helicone_row(request_properties=None),
        ])
        assert [a.agent_name for a in adapter.fetch_agents()] == ["session-42", "model-gpt-6.2-sol"]

    def test_failed_runs(self, adapter):
        self.serve(adapter, [
            helicone_row(response_status=500),
            helicone_row(response_status=None),
        ])
        assert [(r.status, r.error_type) for r in adapter.fetch_runs()] == [
            ("error", "http_500"),
            ("error", "no_response"),
        ]

    def test_error_in_body_is_raised(self, adapter):
        mock_api(adapter, lambda r: httpx.Response(200, json={"data": None, "error": "bad filter"}))
        assert not adapter.test_connection()
        with pytest.raises(AdapterError, match="bad filter"):
            adapter.fetch_runs()


class TestIngestCommand:
    """Run `agentpnl ingest` end to end with only the network mocked."""

    def ingest(self, monkeypatch, tmp_path, handler, *args):
        real_client = httpx.Client
        monkeypatch.setattr(
            httpx, "Client",
            lambda **kw: real_client(**kw, transport=httpx.MockTransport(handler)),
        )
        (tmp_path / "agentpnl.yaml").write_text("company: Test Corp\n")
        return CliRunner().invoke(cli, [
            "ingest", "-c", str(tmp_path / "agentpnl.yaml"), "--db", str(tmp_path / "test.db"),
            *args,
        ])

    @pytest.mark.parametrize(("args", "rows"), [
        (["-s", "langfuse", "--langfuse-public-key", "pk", "--langfuse-secret-key", "sk"],
         [generation(id="a"), generation(id="b", traceName=None)]),
        (["-s", "helicone", "--helicone-api-key", "key"],
         [helicone_row(request_id="a"), helicone_row(request_id="b", request_properties={})]),
    ])
    def test_ingest_stores_runs(self, monkeypatch, tmp_path, args, rows):
        def handler(request):
            offset = json.loads(request.content)["offset"] if request.content else 0
            return httpx.Response(200, json={"data": rows[offset:], "meta": {}, "error": None})

        result = self.ingest(monkeypatch, tmp_path, handler, *args)
        assert result.exit_code == 0, result.output
        with Database(tmp_path / "test.db") as db:
            stored = db.query("SELECT run_id FROM runs JOIN agents USING (agent_id) ORDER BY 1")
        assert [r["run_id"] for r in stored] == ["a", "b"]

    def test_old_langfuse_server_message(self, monkeypatch, tmp_path):
        result = self.ingest(
            monkeypatch, tmp_path, lambda request: httpx.Response(404),
            "-s", "langfuse", "--langfuse-public-key", "pk", "--langfuse-secret-key", "sk",
        )
        assert result.exit_code == 1
        assert "v4 or later" in result.output
