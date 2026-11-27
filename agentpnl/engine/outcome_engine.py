"""Revenue/value attribution engine — applies outcome rules to agent runs."""

from __future__ import annotations

from dataclasses import dataclass

from agentpnl.config import AgentPnLConfig, OutcomeRule
from agentpnl.models.database import Database


@dataclass
class RunOutcome:
    """Computed outcome/value for a single run."""

    run_id: str
    outcome_type: str = "none"
    outcome_value: float = 0.0
    outcome_method: str = "rule_based"
    confidence: str = "low"
    notes: str = ""


def _find_rule(agent_type: str, rules: list[OutcomeRule]) -> OutcomeRule | None:
    """Find the most specific outcome rule for an agent type."""
    for rule in rules:
        if rule.agent_type == agent_type:
            return rule
    # Fall back to default rule
    for rule in rules:
        if rule.agent_type == "default":
            return rule
    return None


def _apply_cost_replacement(rule: OutcomeRule, run_count: int) -> tuple[float, str]:
    """Value = monthly benchmark / expected runs per month."""
    benchmark = rule.params.get("benchmark", 0)
    # Assume ~20 working days, ~10 runs/day as default
    expected_monthly_runs = rule.params.get("expected_monthly_runs", 200)
    value_per_run = benchmark / expected_monthly_runs if expected_monthly_runs else 0
    return value_per_run, f"Cost replacement: ${benchmark}/mo benchmark, {expected_monthly_runs} expected runs"


def _apply_time_saving(rule: OutcomeRule) -> tuple[float, str]:
    """Value = hourly rate × time saved per run."""
    hourly_rate = rule.params.get("hourly_rate", 0)
    minutes_saved = rule.params.get("avg_time_saved_minutes", 0)
    value = hourly_rate * (minutes_saved / 60)
    return value, f"Time saving: ${hourly_rate}/hr × {minutes_saved}min saved"


def _apply_per_unit(rule: OutcomeRule) -> tuple[float, str]:
    """Value = fixed dollar amount per successful completion."""
    value = rule.params.get("value_per_completion", 0)
    return value, f"Per-unit value: ${value} per completion"


def _apply_revenue_attribution(rule: OutcomeRule) -> tuple[float, str]:
    """Value = attribution % × average deal value (requires user config)."""
    pct = rule.params.get("attribution_pct", 0)
    avg_deal = rule.params.get("avg_deal_value", 0)
    value = pct * avg_deal
    return value, f"Revenue attribution: {pct*100:.1f}% of ${avg_deal} avg deal"


def calculate_outcomes(
    db: Database,
    config: AgentPnLConfig,
) -> list[RunOutcome]:
    """Calculate outcome values for all runs without existing outcome records."""
    runs = db.query(
        """SELECT r.run_id, r.agent_id, r.status, a.agent_type
           FROM runs r
           JOIN agents a ON r.agent_id = a.agent_id
           LEFT JOIN outcomes o ON r.run_id = o.run_id
           WHERE o.run_id IS NULL"""
    )

    outcomes: list[RunOutcome] = []

    for run in runs:
        agent_type = run["agent_type"] or "default"
        status = run["status"]

        rule = _find_rule(agent_type, config.outcome_rules)

        if rule is None or rule.method == "cost_only" or status == "error":
            outcomes.append(RunOutcome(
                run_id=run["run_id"],
                outcome_type="none" if status == "error" else "cost_only",
                outcome_value=0.0,
                outcome_method="rule_based",
                confidence="low",
                notes="Error run — no value attributed" if status == "error" else "Cost tracking only",
            ))
            continue

        value = 0.0
        notes = ""

        if rule.method == "cost_replacement":
            # Count total runs for this agent type to calibrate
            count_result = db.query(
                "SELECT COUNT(*) as cnt FROM runs r JOIN agents a ON r.agent_id = a.agent_id WHERE a.agent_type = ?",
                (agent_type,),
            )
            run_count = count_result[0]["cnt"] if count_result else 1
            value, notes = _apply_cost_replacement(rule, run_count)
            outcome_type = "cost_saving"

        elif rule.method == "time_saving":
            value, notes = _apply_time_saving(rule)
            outcome_type = "time_saving"

        elif rule.method == "per_unit":
            value, notes = _apply_per_unit(rule)
            outcome_type = "revenue"

        elif rule.method == "revenue_attribution":
            value, notes = _apply_revenue_attribution(rule)
            outcome_type = "revenue"

        else:
            outcome_type = "none"
            notes = f"Unknown method: {rule.method}"

        outcomes.append(RunOutcome(
            run_id=run["run_id"],
            outcome_type=outcome_type,
            outcome_value=round(value, 4),
            outcome_method=rule.method,
            confidence="medium" if value > 0 else "low",
            notes=notes,
        ))

    return outcomes


def persist_outcomes(db: Database, outcomes: list[RunOutcome]) -> int:
    """Write computed outcomes to the database."""
    count = 0
    for o in outcomes:
        db.insert_outcome(
            run_id=o.run_id,
            outcome_type=o.outcome_type,
            outcome_value=o.outcome_value,
            outcome_method=o.outcome_method,
            confidence=o.confidence,
            notes=o.notes,
        )
        count += 1
    return count
