"""After Close Year, last year's tests are closed to the new class.

QA 2026-12-12: the lists hid them, but a test id still opened. A new student
could start a quiz published to last year's class and score it into this year.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.routers import student as student_router

YEAR_START = datetime(2027, 6, 1, tzinfo=timezone.utc)


def _run(test_created, year_start=YEAR_START):
    profile = SimpleNamespace(grade=9, school_id=1, additional_subjects=[])
    test = SimpleNamespace(grade=9, school_id=1, subject="Mathematics",
                           created_at=test_created)
    with patch.object(student_router, "get_student_profile_cached",
                      AsyncMock(return_value=profile)), \
         patch.object(student_router, "year_started_at",
                      AsyncMock(return_value=year_start)):
        return asyncio.run(student_router._ensure_test_in_student_grade(test, 5, None))


def test_last_years_test_is_not_found():
    with pytest.raises(HTTPException) as exc:
        _run(YEAR_START - timedelta(days=1))
    assert exc.value.status_code == 404


def test_this_years_test_opens():
    assert _run(YEAR_START + timedelta(minutes=1)) is None


def test_naive_timestamps_compare_as_utc():
    with pytest.raises(HTTPException):
        _run(datetime(2027, 5, 31, 23, 0))


def test_no_current_year_means_no_cutoff():
    assert _run(datetime(2020, 1, 1, tzinfo=timezone.utc), year_start=None) is None
