"""Direct and allocated cost computation for agent runs."""

from __future__ import annotations

from dataclasses import dataclass

from agentpnl.config import AgentPnLConfig
from agentpnl.models.database import Database
from agentpnl.models.pricing import find_pricing, get_model_cost


@dataclass
class RunCost:
    """Computed cost breakdown for a single run."""

    run_id: str
    inference_cost: float = 0.0
    api_cost: float = 0.0
    tool_cost: float = 0.0
    compute_cost: float = 0.0
    total_direct: float = 0.0
    allocated_overhead: float = 0.0
    total_fully_loaded: float = 0.0


def _inference_cost(run, config: AgentPnLConfig) -> float | None:
    """Price one run from the user's config, then built-in pricing. None if neither knows it."""
    model = run["model"] or ""
    prompt_tokens = run["prompt_tokens"] or 0
    completion_tokens = run["completion_tokens"] or 0

    if model in config.model_pricing:
        return config.model_pricing[model].cost_for_tokens(prompt_tokens, completion_tokens)
    return get_model_cost(model, prompt_tokens, completion_tokens, run["started_at"])


def calculate_run_costs(db: Database, config: AgentPnLConfig) -> list[RunCost]:
    """Calculate costs for all runs that don't yet have cost records.

    Runs on a model with no known price are costed at $0; find_unpriced_models() lists them.
    """
    runs = db.query(
        """SELECT r.run_id, r.started_at, r.prompt_tokens, r.completion_tokens, r.model
           FROM runs r
           LEFT JOIN costs c ON r.run_id = c.run_id
           WHERE c.run_id IS NULL"""
    )

    costs: list[RunCost] = []

    for run in runs:
        inference_cost = round(_inference_cost(run, config) or 0.0, 6)
        # api_cost, tool_cost, compute_cost added later
        costs.append(RunCost(
            run_id=run["run_id"],
            inference_cost=inference_cost,
            total_direct=inference_cost,
        ))

    return costs


def reprice_zero_cost_runs(db: Database, config: AgentPnLConfig) -> int:
    """Price runs that were saved at $0 before their model had a price.

    Overhead already allocated to those runs is left as it was. Returns count of runs updated.
    """
    runs = db.query(
        """SELECT r.run_id, r.started_at, r.prompt_tokens, r.completion_tokens, r.model
           FROM runs r
           JOIN costs c ON r.run_id = c.run_id
           WHERE c.inference_cost = 0 AND r.prompt_tokens + r.completion_tokens > 0"""
    )

    count = 0
    conn = db.connect()
    for run in runs:
        cost = round(_inference_cost(run, config) or 0.0, 6)
        if not cost:
            continue
        conn.execute(
            """UPDATE costs
               SET inference_cost = ?,
                   total_direct = total_direct + ?,
                   total_fully_loaded = total_direct + ? + allocated_overhead
               WHERE run_id = ?""",
            (cost, cost, cost, run["run_id"]),
        )
        count += 1
    conn.commit()
    return count


def find_unpriced_models(db: Database, config: AgentPnLConfig) -> dict[str, int]:
    """Models with token usage but no known price, mapped to their run counts."""
    rows = db.query(
        """SELECT COALESCE(model, '') AS model, COUNT(*) AS runs
           FROM runs
           WHERE prompt_tokens + completion_tokens > 0
           GROUP BY COALESCE(model, '')
           ORDER BY runs DESC, model"""
    )
    return {
        row["model"] or "(no model recorded)": row["runs"]
        for row in rows
        if row["model"] not in config.model_pricing and find_pricing(row["model"]) is None
    }


def allocate_overhead(
    costs: list[RunCost],
    config: AgentPnLConfig,
) -> list[RunCost]:
    """Distribute monthly overhead across runs based on allocation method."""
    if not costs or config.overhead.monthly_platform_fees <= 0:
        return costs

    total_overhead = config.overhead.monthly_platform_fees
    method = config.overhead.allocation_method

    if method == "per_run":
        per_run = total_overhead / len(costs)
        for c in costs:
            c.allocated_overhead = round(per_run, 6)
            c.total_fully_loaded = round(c.total_direct + c.allocated_overhead, 6)

    elif method == "proportional_cost":
        total_direct = sum(c.total_direct for c in costs) or 1.0
        for c in costs:
            share = c.total_direct / total_direct
            c.allocated_overhead = round(total_overhead * share, 6)
            c.total_fully_loaded = round(c.total_direct + c.allocated_overhead, 6)

    else:  # per_agent — split by unique agents
        # Group runs by agent, split overhead equally per agent, then per run within agent
        agent_runs: dict[str, list[RunCost]] = {}
        # We'd need agent_id here — for now fall back to per_run
        per_run = total_overhead / len(costs)
        for c in costs:
            c.allocated_overhead = round(per_run, 6)
            c.total_fully_loaded = round(c.total_direct + c.allocated_overhead, 6)

    return costs


def persist_costs(db: Database, costs: list[RunCost]) -> int:
    """Write computed costs to the database. Returns count of rows written."""
    count = 0
    for c in costs:
        db.insert_cost(
            run_id=c.run_id,
            inference_cost=c.inference_cost,
            api_cost=c.api_cost,
            tool_cost=c.tool_cost,
            compute_cost=c.compute_cost,
            total_direct=c.total_direct,
            allocated_overhead=c.allocated_overhead,
            total_fully_loaded=c.total_fully_loaded,
        )
        count += 1
    return count
