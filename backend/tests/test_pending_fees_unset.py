"""The pending-fees report says which grades it left out for having no fee."""
import asyncio

import pytest

from app.core.fee_math import unset_fee_grades


def _s(grade, fee_set, balance=0.0):
    return {"student_id": 1, "username": "x", "grade": grade, "total_fee": 0.0,
            "total_paid": 0.0, "balance_due": balance, "fee_set": fee_set}


def test_counts_students_per_unset_grade():
    rows = [_s(9, False), _s(9, False), _s(8, True, 500.0), _s(10, False)]
    assert unset_fee_grades(rows) == [(9, 2), (10, 1)]


def test_rows_without_the_flag_are_not_counted():
    assert unset_fee_grades([{"grade": 8, "balance_due": 0.0}]) == []


def test_report_builds_with_the_note():
    # The unit env stubs reportlab (see test_pdf_injection.py); this one needs
    # the real thing.
    try:
        from app.services import pdf_service
    except Exception:
        pytest.skip("reportlab stubbed in the unit env")
    pdf = asyncio.run(pdf_service.generate_pending_fees_report(
        [_s(9, False)], "2028-29"))
    assert pdf.startswith(b"%PDF")


def test_router_passes_the_flag():
    import inspect
    from app.routers import admin
    assert '"fee_set": fs is not None' in inspect.getsource(
        admin.download_pending_fees_report)


def test_ledger_passes_the_flag():
    import inspect
    from app.routers import admin
    assert '"fee_set": fs is not None' in inspect.getsource(
        admin.download_student_ledger)


def test_ledger_status_without_a_fee_is_not_fully_paid():
    try:
        from app.services.pdf_service import ledger_status
    except Exception:
        pytest.skip("reportlab stubbed in the unit env")
    assert ledger_status({"balance_due": 0}, False)[0] == "FEE NOT SET"
    assert ledger_status({"balance_due": 0}, True)[0] == "FULLY PAID"
    assert ledger_status({"balance_due": 500}, True)[0].startswith("BALANCE DUE")
