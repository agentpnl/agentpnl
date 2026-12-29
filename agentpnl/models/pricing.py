"""Model pricing registry — built-in pricing for major LLM models."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

_PRICING_FILE = Path(__file__).parent.parent / "data" / "model_pricing.yaml"

# Built-in prices per 1M tokens. Users can override in agentpnl.yaml
DEFAULT_MODEL_PRICING: dict[str, dict] = yaml.safe_load(_PRICING_FILE.read_text())

# What may follow a known model id without changing its price: a snapshot date or number,
# or an alias. Anything else ("-mini", "-pro", "-4-8") can be a differently priced model.
_SAME_PRICE_SUFFIX = re.compile(
    r"[-@](\d{4}-\d{2}-\d{2}|\d{8}|\d{3,4}|latest|preview|instruct)"
)


def find_pricing(model: str) -> dict | None:
    """Return the built-in price entry for a model id, or None if it isn't known."""
    if model in DEFAULT_MODEL_PRICING:
        return DEFAULT_MODEL_PRICING[model]
    for key, pricing in DEFAULT_MODEL_PRICING.items():
        if model.startswith(key) and _SAME_PRICE_SUFFIX.fullmatch(model[len(key):]):
            return pricing
    return None


def get_model_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    run_date: str | None = None,
) -> float | None:
    """Calculate cost for a model run. Returns None if model not in registry.

    ``run_date`` is the run's ISO date or timestamp, used for models whose price has changed.
    Without it, the latest listed price applies.
    """
    pricing = find_pricing(model)
    if pricing is None:
        return None

    earlier = pricing.get("earlier")
    if earlier and run_date and run_date[:10] <= earlier["through"]:
        pricing = earlier

    return (input_tokens / 1_000_000 * pricing["input_per_1m"]) + (
        output_tokens / 1_000_000 * pricing["output_per_1m"]
    )


def list_known_models() -> list[str]:
    """Return all models in the pricing registry."""
    return sorted(DEFAULT_MODEL_PRICING.keys())
