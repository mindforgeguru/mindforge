"""The pending-fees report says which grades it left out for having no fee."""
import asyncio

from app.services import pdf_service
from app.services.pdf_service import unset_fee_grades


def _s(grade, fee_set, balance=0.0):
    return {"student_id": 1, "username": "x", "grade": grade, "total_fee": 0.0,
            "total_paid": 0.0, "balance_due": balance, "fee_set": fee_set}


def test_counts_students_per_unset_grade():
    rows = [_s(9, False), _s(9, False), _s(8, True, 500.0), _s(10, False)]
    assert unset_fee_grades(rows) == [(9, 2), (10, 1)]


def test_rows_without_the_flag_are_not_counted():
    assert unset_fee_grades([{"grade": 8, "balance_due": 0.0}]) == []


def test_report_builds_with_the_note():
    pdf = asyncio.run(pdf_service.generate_pending_fees_report(
        [_s(9, False)], "2028-29"))
    assert pdf.startswith(b"%PDF")
