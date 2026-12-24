"""Tests for billing pagination, discounts, customer lookup, rounding, and reporting."""

import pytest

from billing.customer import Address, Customer, get_billing_city
from billing.discounts import calculate_discount_rate, discounted_total
from billing.invoice import apply_tax_and_round, slice_items, subtotal
from billing.reporting import build_summary_line


def test_slice_items_first_and_middle_pages():
    items = ["a", "b", "c", "d", "e", "f", "g"]
    assert slice_items(items, page=1, page_size=3) == ["a", "b", "c"]
    assert slice_items(items, page=2, page_size=3) == ["d", "e", "f"]
    assert slice_items(items, page=3, page_size=3) == ["g"]


def test_slice_items_invalid_args():
    with pytest.raises(ValueError):
        slice_items([1, 2], page=0, page_size=2)
    with pytest.raises(ValueError):
        slice_items([1, 2], page=1, page_size=0)


def test_discount_rate_branches():
    assert calculate_discount_rate(600, "enterprise") == pytest.approx(0.20)
    assert calculate_discount_rate(500, "enterprise") == pytest.approx(0.20)
    assert calculate_discount_rate(200, "enterprise") == pytest.approx(0.12)
    assert calculate_discount_rate(500, "gold") == pytest.approx(0.15)
    assert calculate_discount_rate(300, "gold") == pytest.approx(0.08)
    assert calculate_discount_rate(200, "standard") == pytest.approx(0.05)
    assert calculate_discount_rate(199.99, "standard") == pytest.approx(0.0)


def test_discounted_total():
    assert discounted_total(1000, "gold") == pytest.approx(850.0)
    assert discounted_total(100, "standard") == pytest.approx(100.0)


def test_get_billing_city_handles_missing_address():
    cust_with_addr = Customer("c1", "Ada", address=Address("1 Main", "  London  ", "E1"))
    cust_no_addr = Customer("c2", "Grace", address=None)
    cust_blank = Customer("c3", "Linus", address=Address("2 Oak", "   ", "90210"))
    assert get_billing_city(cust_with_addr) == "London"
    assert get_billing_city(cust_no_addr) == "UNKNOWN"
    assert get_billing_city(None) == "UNKNOWN"
    assert get_billing_city(cust_blank, default="N/A") == "N/A"


def test_subtotal_calculation():
    assert subtotal([(2, 12.5), (3, 1.10)]) == pytest.approx(28.30)


def test_apply_tax_and_round_half_up():
    assert apply_tax_and_round(10.00, 0.0005) == 10.01  # 10.005 -> 10.01 (not 10.00)
    assert apply_tax_and_round(1.00, 0.005) == 1.01     # 1.005 -> 1.01
    assert apply_tax_and_round(2.50, 0.07) == 2.68      # 2.675 -> 2.68 (not 2.67)
    assert apply_tax_and_round(100.00, 0.0825) == 108.25


def test_build_summary_line():
    cust = Customer("c1", "Ada", address=Address("1 Main", "Paris", "75001"))
    assert build_summary_line(cust, 42.5) == "Ada (Paris): $42.50"
