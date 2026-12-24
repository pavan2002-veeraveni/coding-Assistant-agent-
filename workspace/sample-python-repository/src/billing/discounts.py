"""Tier-based discount calculation."""

from __future__ import annotations


def calculate_discount_rate(amount: float, tier: str = "standard") -> float:
    """Return the discount fraction for an order amount and customer tier.

    Rules:
    - enterprise: 20% for orders >= 500, otherwise 12%
    - gold: 15% for orders >= 500, otherwise 8%
    - standard: 5% for orders >= 200, otherwise 0%
    """
    normalized_tier = tier.strip().lower()
    if normalized_tier == "enterprise":
        return 0.20 if amount >= 500 else 0.12
    if normalized_tier == "gold":
        return 0.15 if amount >= 500 else 0.08
    if amount >= 200:
        return 0.05
    return 0.0


def discounted_total(amount: float, tier: str = "standard") -> float:
    """Return the order total after applying the tier discount."""
    if amount < 0:
        raise ValueError("amount must be non-negative")
    rate = calculate_discount_rate(amount, tier)
    return round(amount * (1.0 - rate), 2)
