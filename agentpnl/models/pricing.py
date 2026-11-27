"""Model pricing registry — built-in pricing for major LLM models."""

from __future__ import annotations

# Pricing as of November 2026 (per 1M tokens)
# Users can override in agentpnl.yaml
DEFAULT_MODEL_PRICING: dict[str, dict[str, float]] = {
    # OpenAI
    "gpt-4o": {"input_per_1m": 2.50, "output_per_1m": 10.00},
    "gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60},
    "gpt-4-turbo": {"input_per_1m": 10.00, "output_per_1m": 30.00},
    "gpt-3.5-turbo": {"input_per_1m": 0.50, "output_per_1m": 1.50},
    "o1": {"input_per_1m": 15.00, "output_per_1m": 60.00},
    "o1-mini": {"input_per_1m": 3.00, "output_per_1m": 12.00},
    "o3-mini": {"input_per_1m": 1.10, "output_per_1m": 4.40},
    # Anthropic
    "claude-opus-4": {"input_per_1m": 15.00, "output_per_1m": 75.00},
    "claude-sonnet-4": {"input_per_1m": 3.00, "output_per_1m": 15.00},
    "claude-haiku-3.5": {"input_per_1m": 0.80, "output_per_1m": 4.00},
    "claude-sonnet-3.5": {"input_per_1m": 3.00, "output_per_1m": 15.00},
    # Google
    "gemini-2.0-flash": {"input_per_1m": 0.10, "output_per_1m": 0.40},
    "gemini-2.0-pro": {"input_per_1m": 1.25, "output_per_1m": 10.00},
    "gemini-1.5-pro": {"input_per_1m": 1.25, "output_per_1m": 5.00},
    "gemini-1.5-flash": {"input_per_1m": 0.075, "output_per_1m": 0.30},
    # Meta (via API providers)
    "llama-3.1-405b": {"input_per_1m": 3.00, "output_per_1m": 3.00},
    "llama-3.1-70b": {"input_per_1m": 0.80, "output_per_1m": 0.80},
    "llama-3.1-8b": {"input_per_1m": 0.10, "output_per_1m": 0.10},
    # Mistral
    "mistral-large": {"input_per_1m": 2.00, "output_per_1m": 6.00},
    "mistral-small": {"input_per_1m": 0.20, "output_per_1m": 0.60},
}


def get_model_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Calculate cost for a model run. Returns None if model not in registry."""
    pricing = DEFAULT_MODEL_PRICING.get(model)
    if pricing is None:
        # Try partial match (e.g., "gpt-4o-2024-08-06" -> "gpt-4o")
        for key in DEFAULT_MODEL_PRICING:
            if model.startswith(key):
                pricing = DEFAULT_MODEL_PRICING[key]
                break

    if pricing is None:
        return None

    return (input_tokens / 1_000_000 * pricing["input_per_1m"]) + (
        output_tokens / 1_000_000 * pricing["output_per_1m"]
    )


def list_known_models() -> list[str]:
    """Return all models in the pricing registry."""
    return sorted(DEFAULT_MODEL_PRICING.keys())
