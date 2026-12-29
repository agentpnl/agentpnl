"""P&L assembly per agent — the core financial report data."""

from __future__ import annotations

from dataclasses import dataclass, field

from agentpnl.config import AgentPnLConfig
from agentpnl.engine.cost_calculator import find_unpriced_models
from agentpnl.models.database import Database


@dataclass
class AgentPnL:
    """Profit & Loss statement for a single agent."""

    agent_id: str
    agent_name: str
    agent_type: str
    total_runs: int = 0
    successful_runs: int = 0
    failed_runs: int = 0
    error_rate: float = 0.0

    # Revenue / Value
    gross_value: float = 0.0

    # Costs
    inference_cost: float = 0.0
    api_cost: float = 0.0
    tool_cost: float = 0.0
    compute_cost: float = 0.0
    total_direct_cost: float = 0.0
    allocated_overhead: float = 0.0
    error_cost: float = 0.0
    total_cost: float = 0.0

    # Margins
    gross_margin: float = 0.0
    net_contribution: float = 0.0
    contribution_margin_pct: float = 0.0
    cost_per_run: float = 0.0
    cost_per_successful_run: float = 0.0
    roi: float = 0.0

    @property
    def is_profitable(self) -> bool:
        return self.net_contribution > 0


@dataclass
class PortfolioPnL:
    """Aggregate P&L across all agents."""

    agents: list[AgentPnL]
    total_runs: int = 0
    total_value: float = 0.0
    total_cost: float = 0.0
    net_contribution: float = 0.0
    portfolio_roi: float = 0.0
    profitable_agents: int = 0
    unprofitable_agents: int = 0
    company: str = ""
    currency: str = "USD"
    reporting_period: str = "monthly"
    # Models with token usage but no known price -> run count. Their inference cost is $0.
    unpriced_models: dict[str, int] = field(default_factory=dict)


def build_agent_pnl(db: Database, config: AgentPnLConfig) -> PortfolioPnL:
    """Assemble P&L for every agent in the database."""

    agents_data = db.query(
        """SELECT
            a.agent_id,
            a.agent_name,
            a.agent_type,
            COUNT(r.run_id) as total_runs,
            SUM(CASE WHEN r.status = 'success' THEN 1 ELSE 0 END) as successful_runs,
            SUM(CASE WHEN r.status = 'error' THEN 1 ELSE 0 END) as failed_runs,
            COALESCE(SUM(c.inference_cost), 0) as inference_cost,
            COALESCE(SUM(c.api_cost), 0) as api_cost,
            COALESCE(SUM(c.tool_cost), 0) as tool_cost,
            COALESCE(SUM(c.compute_cost), 0) as compute_cost,
            COALESCE(SUM(c.total_direct), 0) as total_direct_cost,
            COALESCE(SUM(c.allocated_overhead), 0) as allocated_overhead,
            COALESCE(SUM(o.outcome_value), 0) as gross_value
        FROM agents a
        LEFT JOIN runs r ON a.agent_id = r.agent_id
        LEFT JOIN costs c ON r.run_id = c.run_id
        LEFT JOIN outcomes o ON r.run_id = o.run_id
        GROUP BY a.agent_id
        ORDER BY COALESCE(SUM(o.outcome_value), 0) - COALESCE(SUM(c.total_direct), 0) DESC"""
    )

    error_cost_default = config.error_costs.default_error_cost
    agent_pnls: list[AgentPnL] = []

    for row in agents_data:
        total_runs = row["total_runs"] or 0
        successful = row["successful_runs"] or 0
        failed = row["failed_runs"] or 0
        gross_value = row["gross_value"] or 0
        total_direct = row["total_direct_cost"] or 0
        overhead = row["allocated_overhead"] or 0
        error_cost = failed * error_cost_default

        total_cost = total_direct + overhead + error_cost
        gross_margin = gross_value - total_direct
        net_contribution = gross_value - total_cost

        pnl = AgentPnL(
            agent_id=row["agent_id"],
            agent_name=row["agent_name"],
            agent_type=row["agent_type"] or "default",
            total_runs=total_runs,
            successful_runs=successful,
            failed_runs=failed,
            error_rate=round(failed / total_runs, 4) if total_runs else 0,
            gross_value=round(gross_value, 2),
            inference_cost=round(row["inference_cost"] or 0, 2),
            api_cost=round(row["api_cost"] or 0, 2),
            tool_cost=round(row["tool_cost"] or 0, 2),
            compute_cost=round(row["compute_cost"] or 0, 2),
            total_direct_cost=round(total_direct, 2),
            allocated_overhead=round(overhead, 2),
            error_cost=round(error_cost, 2),
            total_cost=round(total_cost, 2),
            gross_margin=round(gross_margin, 2),
            net_contribution=round(net_contribution, 2),
            contribution_margin_pct=round(net_contribution / gross_value * 100, 1) if gross_value else 0,
            cost_per_run=round(total_cost / total_runs, 4) if total_runs else 0,
            cost_per_successful_run=round(total_cost / successful, 4) if successful else 0,
            roi=round(net_contribution / total_cost * 100, 1) if total_cost else 0,
        )
        agent_pnls.append(pnl)

    total_value = sum(a.gross_value for a in agent_pnls)
    total_cost = sum(a.total_cost for a in agent_pnls)

    portfolio = PortfolioPnL(
        agents=agent_pnls,
        total_runs=sum(a.total_runs for a in agent_pnls),
        total_value=round(total_value, 2),
        total_cost=round(total_cost, 2),
        net_contribution=round(total_value - total_cost, 2),
        portfolio_roi=round((total_value - total_cost) / total_cost * 100, 1) if total_cost else 0,
        profitable_agents=sum(1 for a in agent_pnls if a.is_profitable),
        unprofitable_agents=sum(1 for a in agent_pnls if not a.is_profitable),
        company=config.company,
        currency=config.currency,
        reporting_period=config.reporting_period,
        unpriced_models=find_unpriced_models(db, config),
    )

    return portfolio
