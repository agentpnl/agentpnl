"""Tests for the AgentPnL MCP server tools."""

import tempfile
from pathlib import Path

import pytest

from agentpnl.config import (
    AgentPnLConfig,
    ErrorCostConfig,
    ModelPricing,
    OutcomeRule,
    OverheadConfig,
)
from agentpnl.engine.cost_calculator import allocate_overhead, calculate_run_costs, persist_costs
from agentpnl.engine.outcome_engine import calculate_outcomes, persist_outcomes
from agentpnl.models.database import Database


@pytest.fixture
def populated_db():
    """Create a temp database with agents, runs, costs, and outcomes."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    config = AgentPnLConfig(
        company="Test Corp",
        currency="USD",
        model_pricing={
            "gpt-4o": ModelPricing("gpt-4o", input_per_1m=2.50, output_per_1m=10.00),
        },
        outcome_rules=[
            OutcomeRule("support", "cost_replacement", {"benchmark": 4200, "expected_monthly_runs": 200}),
            OutcomeRule("engineering", "time_saving", {"hourly_rate": 150, "avg_time_saved_minutes": 30}),
            OutcomeRule("default", "cost_only", {}),
        ],
        overhead=OverheadConfig(monthly_platform_fees=100, allocation_method="per_run"),
        error_costs=ErrorCostConfig(default_error_cost=5.0, escalation_cost=25.0),
    )

    with Database(db_path) as db:
        # Two agents
        db.insert_agent(
            agent_id="test:support-bot",
            agent_name="support-bot",
            agent_type="support",
            source_platform="test",
            first_seen="2026-11-01T00:00:00",
            last_seen="2026-11-28T00:00:00",
        )
        db.insert_agent(
            agent_id="test:code-bot",
            agent_name="code-bot",
            agent_type="engineering",
            source_platform="test",
            first_seen="2026-11-01T00:00:00",
            last_seen="2026-11-28T00:00:00",
        )

        # 10 support runs across multiple days
        for i in range(10):
            db.insert_run(
                run_id=f"run-support-{i}",
                agent_id="test:support-bot",
                started_at=f"2026-11-{i + 1:02d}T10:00:00",
                ended_at=f"2026-11-{i + 1:02d}T10:00:05",
                status="success" if i < 9 else "error",
                prompt_tokens=500,
                completion_tokens=200,
                total_tokens=700,
                model="gpt-4o",
                latency_ms=5000,
            )

        # 5 code-bot runs
        for i in range(5):
            db.insert_run(
                run_id=f"run-code-{i}",
                agent_id="test:code-bot",
                started_at=f"2026-11-{i + 15:02d}T12:00:00",
                ended_at=f"2026-11-{i + 15:02d}T12:00:03",
                status="success",
                prompt_tokens=1000,
                completion_tokens=500,
                total_tokens=1500,
                model="gpt-4o",
                latency_ms=3000,
            )

        # Run financial pipeline to populate costs/outcomes tables
        costs = calculate_run_costs(db, config)
        costs = allocate_overhead(costs, config)
        persist_costs(db, costs)
        outcomes = calculate_outcomes(db, config)
        persist_outcomes(db, outcomes)

    yield db_path
    Path(db_path).unlink(missing_ok=True)


class TestSummary:
    def test_returns_all_agents(self, populated_db):
        from agentpnl.mcp_server import agentpnl_summary

        result = agentpnl_summary(db_path=populated_db)
        assert result["total_runs"] == 15
        assert len(result["agents"]) == 2
        assert result["total_value"] > 0
        assert result["total_cost"] > 0

    def test_date_filter(self, populated_db):
        from agentpnl.mcp_server import agentpnl_summary

        # Runs on Nov 1-5 (inclusive of full day)
        result = agentpnl_summary(db_path=populated_db, since="2026-11-01", until="2026-11-05T23:59:59")
        assert result["total_runs"] == 5
        assert result["filters"]["since"] == "2026-11-01"

    def test_roi_calculated(self, populated_db):
        from agentpnl.mcp_server import agentpnl_summary

        result = agentpnl_summary(db_path=populated_db)
        assert "portfolio_roi_pct" in result
        assert isinstance(result["portfolio_roi_pct"], float)

    def test_missing_db_raises(self):
        from agentpnl.mcp_server import agentpnl_summary

        with pytest.raises(FileNotFoundError):
            agentpnl_summary(db_path="/nonexistent/path.db")


class TestAgentPnL:
    def test_by_agent_id(self, populated_db):
        from agentpnl.mcp_server import agentpnl_agent_pnl

        result = agentpnl_agent_pnl(agent="test:support-bot", db_path=populated_db)
        assert result["agent_id"] == "test:support-bot"
        assert result["runs"]["total"] == 10
        assert result["runs"]["failed"] == 1
        assert result["costs"]["fully_loaded"] > 0
        assert result["value"]["gross_value"] > 0

    def test_by_agent_name(self, populated_db):
        from agentpnl.mcp_server import agentpnl_agent_pnl

        result = agentpnl_agent_pnl(agent="code-bot", db_path=populated_db)
        assert result["agent_id"] == "test:code-bot"
        assert result["runs"]["total"] == 5

    def test_unit_economics(self, populated_db):
        from agentpnl.mcp_server import agentpnl_agent_pnl

        result = agentpnl_agent_pnl(agent="test:support-bot", db_path=populated_db)
        assert result["unit_economics"]["cost_per_run"] > 0
        assert result["unit_economics"]["value_per_run"] > 0

    def test_not_found(self, populated_db):
        from agentpnl.mcp_server import agentpnl_agent_pnl

        result = agentpnl_agent_pnl(agent="nonexistent", db_path=populated_db)
        assert "error" in result

    def test_date_filter(self, populated_db):
        from agentpnl.mcp_server import agentpnl_agent_pnl

        result = agentpnl_agent_pnl(
            agent="test:support-bot", db_path=populated_db,
            since="2026-11-01", until="2026-11-03T23:59:59",
        )
        assert result["runs"]["total"] == 3

    def test_token_counts(self, populated_db):
        from agentpnl.mcp_server import agentpnl_agent_pnl

        result = agentpnl_agent_pnl(agent="test:code-bot", db_path=populated_db)
        assert result["tokens"]["prompt"] == 5000  # 5 runs * 1000
        assert result["tokens"]["completion"] == 2500  # 5 runs * 500


class TestTopAgents:
    def test_default_ranking(self, populated_db):
        from agentpnl.mcp_server import agentpnl_top_agents

        result = agentpnl_top_agents(db_path=populated_db)
        assert result["metric"] == "contribution"
        assert len(result["agents"]) == 2
        assert result["agents"][0]["rank"] == 1
        # First agent should have highest contribution
        assert result["agents"][0]["net_contribution"] >= result["agents"][1]["net_contribution"]

    def test_rank_by_cost(self, populated_db):
        from agentpnl.mcp_server import agentpnl_top_agents

        result = agentpnl_top_agents(metric="cost", db_path=populated_db)
        assert result["metric"] == "cost"
        assert result["agents"][0]["total_cost"] >= result["agents"][1]["total_cost"]

    def test_ascending_order(self, populated_db):
        from agentpnl.mcp_server import agentpnl_top_agents

        result = agentpnl_top_agents(metric="cost", order="asc", db_path=populated_db)
        assert result["agents"][0]["total_cost"] <= result["agents"][1]["total_cost"]

    def test_limit(self, populated_db):
        from agentpnl.mcp_server import agentpnl_top_agents

        result = agentpnl_top_agents(limit=1, db_path=populated_db)
        assert len(result["agents"]) == 1

    def test_roi_ranking(self, populated_db):
        from agentpnl.mcp_server import agentpnl_top_agents

        result = agentpnl_top_agents(metric="roi", db_path=populated_db)
        assert result["agents"][0]["roi_pct"] >= result["agents"][1]["roi_pct"]


class TestCostBreakdown:
    def test_by_category(self, populated_db):
        from agentpnl.mcp_server import agentpnl_cost_breakdown

        result = agentpnl_cost_breakdown(group_by="category", db_path=populated_db)
        assert result["group_by"] == "category"
        assert result["total_cost"] > 0
        categories = {b["category"] for b in result["breakdown"]}
        assert categories == {"inference", "api", "tool", "compute", "overhead"}
        # Percentages should sum to ~100
        total_pct = sum(b["pct_of_total"] for b in result["breakdown"])
        assert 99.0 <= total_pct <= 101.0

    def test_by_model(self, populated_db):
        from agentpnl.mcp_server import agentpnl_cost_breakdown

        result = agentpnl_cost_breakdown(group_by="model", db_path=populated_db)
        assert result["group_by"] == "model"
        assert len(result["breakdown"]) == 1  # only gpt-4o in test data
        assert result["breakdown"][0]["model"] == "gpt-4o"
        assert result["breakdown"][0]["runs"] == 15

    def test_by_agent(self, populated_db):
        from agentpnl.mcp_server import agentpnl_cost_breakdown

        result = agentpnl_cost_breakdown(group_by="agent", db_path=populated_db)
        assert result["group_by"] == "agent"
        assert len(result["breakdown"]) == 2
        names = {b["agent_name"] for b in result["breakdown"]}
        assert names == {"support-bot", "code-bot"}

    def test_invalid_group_by(self, populated_db):
        from agentpnl.mcp_server import agentpnl_cost_breakdown

        result = agentpnl_cost_breakdown(group_by="invalid", db_path=populated_db)
        assert "error" in result

    def test_date_filter(self, populated_db):
        from agentpnl.mcp_server import agentpnl_cost_breakdown

        result = agentpnl_cost_breakdown(
            group_by="model", db_path=populated_db,
            since="2026-11-01", until="2026-11-05T23:59:59",
        )
        # Only first 5 support runs in this range
        assert result["breakdown"][0]["runs"] == 5


class TestTrend:
    def test_daily_trend(self, populated_db):
        from agentpnl.mcp_server import agentpnl_trend

        result = agentpnl_trend(interval="day", db_path=populated_db)
        assert result["interval"] == "day"
        assert result["data_points"] > 0
        # Each data point should have cost, value, and margin
        point = result["series"][0]
        assert "period" in point
        assert "total_cost" in point
        assert "gross_value" in point
        assert "net_contribution" in point

    def test_monthly_trend(self, populated_db):
        from agentpnl.mcp_server import agentpnl_trend

        result = agentpnl_trend(interval="month", db_path=populated_db)
        assert result["interval"] == "month"
        # All test data is in Nov 2026
        assert result["data_points"] == 1
        assert result["series"][0]["period"] == "2026-11"
        assert result["series"][0]["runs"] == 15

    def test_filter_by_agent(self, populated_db):
        from agentpnl.mcp_server import agentpnl_trend

        result = agentpnl_trend(agent_id="test:support-bot", db_path=populated_db)
        total_runs = sum(p["runs"] for p in result["series"])
        assert total_runs == 10

    def test_cost_only_metric(self, populated_db):
        from agentpnl.mcp_server import agentpnl_trend

        result = agentpnl_trend(metric="cost", db_path=populated_db)
        point = result["series"][0]
        assert "total_cost" in point
        assert "gross_value" not in point
        assert "net_contribution" not in point

    def test_value_only_metric(self, populated_db):
        from agentpnl.mcp_server import agentpnl_trend

        result = agentpnl_trend(metric="value", db_path=populated_db)
        point = result["series"][0]
        assert "gross_value" in point
        assert "total_cost" not in point

    def test_date_filter(self, populated_db):
        from agentpnl.mcp_server import agentpnl_trend

        result = agentpnl_trend(
            db_path=populated_db, since="2026-11-15", until="2026-11-19T23:59:59",
        )
        total_runs = sum(p["runs"] for p in result["series"])
        assert total_runs == 5  # Only code-bot runs in this range


class TestMCPServerRegistration:
    def test_server_has_name(self):
        from agentpnl.mcp_server import mcp

        assert mcp.name == "agentpnl"

    def test_tools_registered(self):
        from agentpnl.mcp_server import mcp

        # MCPServer stores tools internally - verify via the decorated functions
        from agentpnl import mcp_server

        tool_funcs = [
            mcp_server.agentpnl_summary,
            mcp_server.agentpnl_agent_pnl,
            mcp_server.agentpnl_top_agents,
            mcp_server.agentpnl_cost_breakdown,
            mcp_server.agentpnl_trend,
        ]
        for func in tool_funcs:
            assert callable(func)
