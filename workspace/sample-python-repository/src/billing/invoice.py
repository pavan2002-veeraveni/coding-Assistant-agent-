"""Invoice calculation and pagination helpers."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Sequence, TypeVar

T = TypeVar("T")


def subtotal(line_items: Sequence[tuple[int, float]]) -> float:
    """Compute invoice subtotal from (quantity, unit_price) tuples."""
    total = Decimal("0")
    for qty, price in line_items:
        if qty < 0 or price < 0:
            raise ValueError("quantity and price must be non-negative")
        total += Decimal(str(qty)) * Decimal(str(price))
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def slice_items(items: Sequence[T], page: int, page_size: int) -> list[T]:
    """Return the 1-indexed page slice containing up to page_size items."""
    if page < 1:
        raise ValueError("page must be >= 1")
    if page_size < 1:
        raise ValueError("page_size must be >= 1")
    start = (page - 1) * page_size
    end = start + page_size
    return list(items[start:end])


def apply_tax_and_round(amount: float | Decimal, tax_rate: float | Decimal) -> float:
    """Apply tax rate and round to cents using financial ROUND_HALF_UP."""
    dec_amount = Decimal(str(amount))
    dec_tax = Decimal(str(tax_rate))
    if dec_amount < 0 or dec_tax < 0:
        raise ValueError("amount and tax_rate must be non-negative")
    gross = dec_amount * (Decimal("1") + dec_tax)
    rounded = gross.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(rounded)
