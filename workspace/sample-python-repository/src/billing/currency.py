"""Currency formatting helpers."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


def format_usd(amount: Decimal | float | int) -> str:
    """Format a numeric amount as a USD currency string."""
    quantized = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"${quantized:,.2f}"
