"""Focused tests for pagination boundary behavior."""

from billing.invoice import slice_items


def test_slice_items_exact_page_size():
    assert slice_items([10, 20, 30, 40], page=1, page_size=4) == [10, 20, 30, 40]


def test_slice_items_past_end_returns_empty():
    assert slice_items([10, 20], page=3, page_size=2) == []
