"""Invoice summary reporting."""

from __future__ import annotations

from billing.currency import format_usd
from billing.customer import Customer, get_billing_city


def build_summary_line(customer: Customer, total: float) -> str:
    """Return a single-line billing summary for a customer and total."""
    city = get_billing_city(customer)
    return f"{customer.name} ({city}): {format_usd(total)}"
