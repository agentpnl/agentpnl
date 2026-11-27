"""Direct and allocated cost computation for agent runs."""

from __future__ import annotations

from dataclasses import dataclass

from agentpnl.config import AgentPnLConfig
from agentpnl.models.database import Database
from agentpnl.models.pricing import get_model_cost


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


def calculate_run_costs(db: Database, config: AgentPnLConfig) -> list[RunCost]:
    """Calculate costs for all runs that don't yet have cost records."""
    runs = db.query(
        """SELECT r.run_id, r.prompt_tokens, r.completion_tokens, r.model
           FROM runs r
           LEFT JOIN costs c ON r.run_id = c.run_id
           WHERE c.run_id IS NULL"""
    )

    costs: list[RunCost] = []

    for run in runs:
        model = run["model"] or ""
        prompt_tokens = run["prompt_tokens"] or 0
        completion_tokens = run["completion_tokens"] or 0

        # Calculate inference cost from model pricing
        # First check user config, then fall back to built-in pricing
        inference_cost = 0.0
        if model in config.model_pricing:
            inference_cost = config.model_pricing[model].cost_for_tokens(
                prompt_tokens, completion_tokens
            )
        else:
            cost = get_model_cost(model, prompt_tokens, completion_tokens)
            if cost is not None:
                inference_cost = cost

        total_direct = inference_cost  # api_cost, tool_cost, compute_cost added later

        rc = RunCost(
            run_id=run["run_id"],
            inference_cost=round(inference_cost, 6),
            total_direct=round(total_direct, 6),
        )
        costs.append(rc)

    return costs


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
