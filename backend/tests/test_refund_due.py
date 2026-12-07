"""
Money paid beyond a student's fee shows as "refund due".

Removing an optional subject, or moving a student to a cheaper grade, after
they paid in full used to leave "₹25,000 paid of ₹20,000, balance ₹0" with the
₹5,000 surplus shown nowhere (local stack, 7 Dec 2026). By the user's choice
the change is allowed and the surplus is shown to the admin and the family.
"""

import inspect

import pytest

from app.core.fee_math import refund_due
from app.schemas.fees import StudentFeeSummary


def test_refund_is_what_was_paid_beyond_the_fee():
    assert refund_due(20000, 25000) == 5000
    assert refund_due(20000, 20000) == 0
    assert refund_due(20000, 3000) == 0


def test_no_refund_when_the_fee_is_not_set():
    # Nothing to measure the payment against yet.
    assert refund_due(0, 3000, fee_set=False) == 0


def _summary(**kw):
    base = dict(student_id=1, academic_year="2028-29", grade=8, total_fee=20000,
                total_paid=25000, balance_due=0, payments=[])
    return StudentFeeSummary(**{**base, **kw})


def test_family_fee_summary_carries_the_refund():
    assert _summary().refund_due == 5000
    assert _summary(total_paid=10000, balance_due=10000).refund_due == 0
    assert _summary(total_fee=0, fee_set=False, total_paid=3000).refund_due == 0


def test_admin_summary_and_ledger_carry_the_refund():
    from app.routers import admin
    for fn in (admin.get_all_fee_summaries, admin.download_student_ledger):
        assert "refund_due(" in inspect.getsource(fn), fn.__name__


def test_ledger_says_refund_due():
    # The unit env stubs reportlab (see test_pending_fees_unset.py).
    try:
        from app.services.pdf_service import ledger_status
    except Exception:
        pytest.skip("reportlab stubbed in the unit env")
    text, _ = ledger_status({"balance_due": 0, "refund_due": 5000}, True)
    assert text == "REFUND DUE: Rs.5,000.00"
    assert ledger_status({"balance_due": 0, "refund_due": 0}, True)[0] == "FULLY PAID"
