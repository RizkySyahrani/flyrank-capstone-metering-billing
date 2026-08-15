from __future__ import annotations

from typing import Any, Dict, Optional


PRICING = {
    "api_calls": 0.01,
    "ai_tokens": {
        "input_tokens": 0.01,
        "cached_input_tokens": 0.005,
        "output_tokens": 0.02,
        "reasoning_tokens": 0.02,
    },
}


def calculate_cost(usage_type: str, quantity: int, token_breakdown: Optional[Dict[str, int]] = None) -> int:
    if usage_type == "api_calls":
        return int(round(quantity * PRICING["api_calls"] * 100))

    breakdown = token_breakdown or {}
    input_tokens = breakdown.get("input_tokens", 0)
    cached_input_tokens = breakdown.get("cached_input_tokens", 0)
    output_tokens = breakdown.get("output_tokens", 0)
    reasoning_tokens = breakdown.get("reasoning_tokens", 0)

    total_dollars = (
        input_tokens * PRICING["ai_tokens"]["input_tokens"]
        + cached_input_tokens * PRICING["ai_tokens"]["cached_input_tokens"]
        + output_tokens * PRICING["ai_tokens"]["output_tokens"]
        + reasoning_tokens * PRICING["ai_tokens"]["reasoning_tokens"]
    )
    return int(round(total_dollars * 100))


def get_usage_status(plan_name: str, usage_type: str, current_total: int, quantity: int) -> tuple[str, str]:
    plan_limits = {
        "free": {"api_calls": 1000, "ai_tokens": 100000},
        "pro": {"api_calls": 50000, "ai_tokens": 500000},
    }
    limit = plan_limits.get(plan_name.lower(), plan_limits["free"]).get(usage_type, 0)

    if current_total + quantity > limit:
        if plan_name.lower() == "free":
            return "402", "Payment required: your free plan quota has been exhausted. Upgrade to Pro to continue."
        return "429", "Usage quota exceeded for this plan."
    return "200", "allowed"
