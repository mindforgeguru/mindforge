"""Paise sums never leave a phantom balance (QA 2026-12-13)."""
from app.core.fee_math import balance_due, would_overpay


def test_split_payment_clears_the_fee():
    paid = round(1000.01 + 0.56, 2)          # 1000.5699999999999 unrounded
    assert balance_due(1000.57, paid) == 0.0
    assert balance_due(1000.57, 1000.01 + 0.56) == 0.0


def test_one_more_paisa_on_a_paid_fee_is_refused():
    assert would_overpay(1000.57, 1000.57, 0.01)
    assert not would_overpay(1000.57, 1000.01, 0.56)
