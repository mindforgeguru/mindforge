"""A school's waiting sign-ups are capped (settings.PENDING_SIGNUPS_CAP, 100).

QA 2026-12-12: one address could add ~7,200 pending accounts an hour. A
student who names a parent not yet in the school takes two places.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.routers import auth


def _db(pending, parent_exists):
    """execute() answers, in order: the school lock, the pending count, and
    (for a student) the parent lookup."""
    def result(value):
        r = MagicMock()
        r.scalar_one.return_value = value
        r.scalar_one_or_none.return_value = value
        return r
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[result([8, 9, 10]), result(pending),
                                        result(1 if parent_exists else None)])
    return db


def _run(pending, role="teacher", parent_exists=False, cap=100):
    payload = SimpleNamespace(role=role, grade=9 if role == "student" else None,
                              parent_username="p" if role == "student" else None)
    # Models are stubs in unit tests, so the query itself is mocked; the live
    # check (QA log) covers the SQL.
    with patch.object(auth.settings, "PENDING_SIGNUPS_CAP", cap), \
         patch.object(auth, "select", MagicMock()), \
         patch.object(auth, "sa_func", MagicMock()):
        asyncio.run(auth._refuse_when_pending_full(
            _db(pending, parent_exists), SimpleNamespace(id=1, name="S"), payload))


def test_room_left_is_allowed():
    _run(99)


def test_full_school_refuses_with_a_clear_message():
    with pytest.raises(HTTPException) as exc:
        _run(100)
    assert exc.value.status_code == 409
    assert "too many sign-up requests" in exc.value.detail


def test_student_with_new_parent_needs_two_places():
    with pytest.raises(HTTPException):
        _run(99, role="student", parent_exists=False)
    _run(98, role="student", parent_exists=False)


def test_student_with_existing_parent_needs_one_place():
    _run(99, role="student", parent_exists=True)


def test_cap_is_a_setting():
    _run(1999, cap=2000)
