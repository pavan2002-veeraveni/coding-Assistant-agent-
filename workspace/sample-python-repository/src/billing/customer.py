"""Customer data structures and billing lookup helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Address:
    street: str
    city: str
    postal_code: str


@dataclass(frozen=True)
class Customer:
    customer_id: str
    name: str
    tier: str = "standard"
    address: Optional[Address] = None


def get_billing_city(customer: Optional[Customer], default: str = "UNKNOWN") -> str:
    """Return the normalized billing city, or default when missing."""
    if customer is None or customer.address is None or not customer.address.city:
        return default
    cleaned = customer.address.city.strip()
    return cleaned if cleaned else default
