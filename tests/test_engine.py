"""Tests for the financial engine — cost calculation, outcomes, P&L assembly."""

import json
import tempfile
from pathlib import Path

import pytest

from agentpnl.config import AgentPnLConfig, ErrorCostConfig, ModelPricing, OutcomeRule, OverheadConfig
from agentpnl.engine.contribution import build_agent_pnl
from agentpnl.engine.cost_calculator import RunCost, allocate_overhead, calculate_run_costs, persist_costs
from agentpnl.engine.outcome_engine import calculate_outcomes, persist_outcomes
from agentpnl.models.database import Database


@pytest.fixture
def config():
    return AgentPnLConfig(
        company="Test Corp",
        currency="USD",
        model_pricing={
            "gpt-4o": ModelPricing("gpt-4o", input_per_1m=2.50, output_per_1m=10.00),
        },
        outcome_rules=[
            OutcomeRule("support", "cost_replacement", {"benchmark": 4200, "expected_monthly_runs": 200}),
            OutcomeRule("default", "cost_only", {}),
        ],
        overhead=OverheadConfig(monthly_platform_fees=100, allocation_method="per_run"),
        error_costs=ErrorCostConfig(default_error_cost=5.0, escalation_cost=25.0),
    )


@pytest.fixture
def db():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    database = Database(db_path)
    database.connect()
    database.initialize()

    # Seed test data
    database.insert_agent(
        agent_id="test:support-bot",
        agent_name="support-bot",
        agent_type="support",
        source_platform="test",
        first_seen="2026-11-01T00:00:00",
        last_seen="2026-11-26T00:00:00",
    )
    database.insert_agent(
        agent_id="test:code-bot",
        agent_name="code-bot",
        agent_type="default",
        source_platform="test",
        first_seen="2026-11-01T00:00:00",
        last_seen="2026-11-26T00:00:00",
    )

    # Add runs
    for i in range(10):
        database.insert_run(
            run_id=f"run-support-{i}",
            agent_id="test:support-bot",
            started_at=f"2026-11-{i+1:02d}T10:00:00",
            ended_at=f"2026-11-{i+1:02d}T10:00:05",
            status="success" if i < 9 else "error",
            prompt_tokens=500,
            completion_tokens=200,
            total_tokens=700,
            model="gpt-4o",
            latency_ms=5000,
        )

    for i in range(5):
        database.insert_run(
            run_id=f"run-code-{i}",
            agent_id="test:code-bot",
            started_at=f"2026-11-{i+1:02d}T12:00:00",
            ended_at=f"2026-11-{i+1:02d}T12:00:03",
            status="success",
            prompt_tokens=1000,
            completion_tokens=500,
            total_tokens=1500,
            model="gpt-4o",
            latency_ms=3000,
        )

    yield database
    database.close()
    Path(db_path).unlink(missing_ok=True)


class TestCostCalculator:
    def test_calculate_run_costs(self, db, config):
        costs = calculate_run_costs(db, config)
        assert len(costs) == 15  # 10 support + 5 code runs
        # gpt-4o: 500 input tokens = $0.00125, 200 output = $0.002 → $0.00325
        support_cost = costs[0]
        assert support_cost.inference_cost == pytest.approx(0.00325, abs=0.0001)

    def test_allocate_overhead_per_run(self, config):
        costs = [RunCost(run_id=f"r{i}", total_direct=0.01) for i in range(10)]
        result = allocate_overhead(costs, config)
        # $100 overhead / 10 runs = $10 each
        assert result[0].allocated_overhead == pytest.approx(10.0, abs=0.01)

    def test_allocate_overhead_proportional(self, config):
        config.overhead.allocation_method = "proportional_cost"
        costs = [
            RunCost(run_id="r0", total_direct=0.90),
            RunCost(run_id="r1", total_direct=0.10),
        ]
        result = allocate_overhead(costs, config)
        assert result[0].allocated_overhead == pytest.approx(90.0, abs=0.01)
        assert result[1].allocated_overhead == pytest.approx(10.0, abs=0.01)


class TestOutcomeEngine:
    def test_cost_replacement_attribution(self, db, config):
        # First persist costs
        costs = calculate_run_costs(db, config)
        persist_costs(db, costs)

        outcomes = calculate_outcomes(db, config)
        support_outcomes = [o for o in outcomes if "support" in o.run_id]
        # support-bot has cost_replacement method
        successful = [o for o in support_outcomes if o.outcome_value > 0]
        assert len(successful) == 9  # 9 success, 1 error

    def test_error_runs_get_no_value(self, db, config):
        costs = calculate_run_costs(db, config)
        persist_costs(db, costs)

        outcomes = calculate_outcomes(db, config)
        error_outcomes = [o for o in outcomes if "error" in o.notes.lower() or o.outcome_value == 0]
        assert any(o.run_id == "run-support-9" for o in error_outcomes)


class TestContribution:
    def test_full_pnl_pipeline(self, db, config):
        # Run the full pipeline
        costs = calculate_run_costs(db, config)
        costs = allocate_overhead(costs, config)
        persist_costs(db, costs)

        outcomes = calculate_outcomes(db, config)
        persist_outcomes(db, outcomes)

        portfolio = build_agent_pnl(db, config)

        assert len(portfolio.agents) == 2
        assert portfolio.total_runs == 15
        assert portfolio.company == "Test Corp"

        # Support bot should have value attributed
        support = next(a for a in portfolio.agents if a.agent_name == "support-bot")
        assert support.gross_value > 0
        assert support.total_cost > 0
        assert support.total_runs == 10
        assert support.failed_runs == 1

        # Code bot should be cost-only
        code = next(a for a in portfolio.agents if a.agent_name == "code-bot")
        assert code.gross_value == 0
        assert code.total_cost > 0
