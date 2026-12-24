"""Focused tests for invoice reporting and currency formatting."""

from billing.currency import format_usd
from billing.customer import Address, Customer
from billing.reporting import build_summary_line


def test_format_usd_rounding():
    assert format_usd(12.345) == "$12.35"
    assert format_usd(1000) == "$1,000.00"


def test_reporting_with_missing_address():
    cust = Customer("c9", "Alan", address=None)
    assert build_summary_line(cust, 99.9) == "Alan (UNKNOWN): $99.90"
