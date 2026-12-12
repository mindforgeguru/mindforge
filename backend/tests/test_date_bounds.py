"""Dates at the edges of the calendar are a 422, not a 500.

Pentest 2026-12-12: reports with to_date=9999-12-31 overflowed stepping a day
past the end, and a payment dated year 1 overflowed converting to UTC.
"""

from datetime import datetime

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.school_time import parse_iso_date
from app.schemas.fees import FeePaymentCreate


@pytest.mark.parametrize("value", ["9999-12-31", "0001-01-01", "1999-12-31", "2101-01-01"])
def test_query_dates_outside_the_school_years_are_refused(value):
    with pytest.raises(HTTPException) as exc:
        parse_iso_date(value, "to_date")
    assert exc.value.status_code == 422


def test_ordinary_query_date_parses():
    assert parse_iso_date("2026-12-12").isoformat() == "2026-12-12"


@pytest.mark.parametrize("value", ["0001-01-01T00:00:00", "0001-01-01T00:00:00+05:30"])
def test_ancient_payment_date_is_a_validation_error(value):
    with pytest.raises(ValidationError):
        FeePaymentCreate(student_id=1, amount=10, paid_at=value)


def test_recent_payment_date_is_kept():
    p = FeePaymentCreate(student_id=1, amount=10, paid_at=datetime(2026, 12, 1, 10, 0))
    assert p.paid_at.year == 2026
