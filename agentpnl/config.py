"""YAML configuration loader and validation for AgentPnL financial rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class ModelPricing:
    """Token pricing for a single LLM model."""

    model: str
    input_per_1m: float
    output_per_1m: float

    def cost_for_tokens(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens / 1_000_000 * self.input_per_1m) + (
            output_tokens / 1_000_000 * self.output_per_1m
        )


@dataclass
class OutcomeRule:
    """How to attribute value for a given agent type."""

    agent_type: str
    method: str  # cost_replacement, time_saving, per_unit, revenue_attribution, cost_only
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class OverheadConfig:
    """Fixed overhead allocation settings."""

    monthly_platform_fees: float = 0.0
    allocation_method: str = "per_run"  # per_run, per_agent, proportional_cost


@dataclass
class ErrorCostConfig:
    """Error and escalation cost defaults."""

    default_error_cost: float = 5.0
    escalation_cost: float = 25.0


@dataclass
class AgentPnLConfig:
    """Top-level configuration loaded from agentpnl.yaml."""

    company: str = "My Company"
    currency: str = "USD"
    reporting_period: str = "monthly"
    model_pricing: dict[str, ModelPricing] = field(default_factory=dict)
    outcome_rules: list[OutcomeRule] = field(default_factory=list)
    overhead: OverheadConfig = field(default_factory=OverheadConfig)
    error_costs: ErrorCostConfig = field(default_factory=ErrorCostConfig)


def load_config(path: str | Path) -> AgentPnLConfig:
    """Load and validate an agentpnl.yaml configuration file."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(path) as f:
        raw = yaml.safe_load(f)

    if not isinstance(raw, dict):
        raise ValueError(f"Invalid config file: expected a YAML mapping, got {type(raw).__name__}")

    config = AgentPnLConfig(
        company=raw.get("company", "My Company"),
        currency=raw.get("currency", "USD"),
        reporting_period=raw.get("reporting_period", "monthly"),
    )

    # Parse model pricing
    for model_name, pricing in raw.get("model_pricing", {}).items():
        config.model_pricing[model_name] = ModelPricing(
            model=model_name,
            input_per_1m=float(pricing.get("input_per_1m", 0)),
            output_per_1m=float(pricing.get("output_per_1m", 0)),
        )

    # Parse outcome rules
    for rule in raw.get("outcome_rules", []):
        agent_type = rule.pop("agent_type", "default")
        method = rule.pop("method", "cost_only")
        config.outcome_rules.append(
            OutcomeRule(agent_type=agent_type, method=method, params=rule)
        )

    # Parse overhead
    overhead_raw = raw.get("overhead", {})
    config.overhead = OverheadConfig(
        monthly_platform_fees=float(overhead_raw.get("monthly_platform_fees", 0)),
        allocation_method=overhead_raw.get("allocation_method", "per_run"),
    )

    # Parse error costs
    error_raw = raw.get("error_costs", {})
    config.error_costs = ErrorCostConfig(
        default_error_cost=float(error_raw.get("default_error_cost", 5.0)),
        escalation_cost=float(error_raw.get("escalation_cost", 25.0)),
    )

    return config


def load_default_pricing() -> dict[str, ModelPricing]:
    """Load built-in model pricing from the bundled data file."""
    data_path = Path(__file__).parent / "data" / "model_pricing.yaml"
    if not data_path.exists():
        return {}

    with open(data_path) as f:
        raw = yaml.safe_load(f)

    pricing = {}
    for model_name, p in raw.items():
        pricing[model_name] = ModelPricing(
            model=model_name,
            input_per_1m=float(p.get("input_per_1m", 0)),
            output_per_1m=float(p.get("output_per_1m", 0)),
        )
    return pricing
