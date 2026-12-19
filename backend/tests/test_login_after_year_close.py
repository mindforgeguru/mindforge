"""After a school starts a new year, last year's username and MPIN are told to
sign up again, not "Invalid username or MPIN" (QA 2026-12-19). A wrong MPIN
learns nothing, and a failed try still counts towards the lockout."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.routers import auth


def _setup(monkeypatch, *, former, mpin_ok, locked=False):
    redis = SimpleNamespace(
        rate_limit=AsyncMock(return_value=False),
        is_user_locked_out=AsyncMock(return_value=locked),
        record_failed_login=AsyncMock(return_value=False),
    )
    monkeypatch.setattr(auth, "redis_manager", redis)
    monkeypatch.setattr(auth, "_get_client_ip", lambda r: "10.0.0.1")
    monkeypatch.setattr(auth, "_resolve_school", AsyncMock(return_value=SimpleNamespace(id=3, name="S")))
    monkeypatch.setattr(auth, "_account_closed_with_year", AsyncMock(return_value=former))
    monkeypatch.setattr(auth, "verify_mpin_constant_time_async", AsyncMock(return_value=mpin_ok))
    monkeypatch.setattr(auth, "note_failed_login", AsyncMock())
    # `select(User)` needs a mapped class; the tests' models are stubs.
    monkeypatch.setattr(auth, "select", MagicMock())
    monkeypatch.setattr(auth, "User", MagicMock())
    db = SimpleNamespace(execute=AsyncMock(return_value=MagicMock(
        scalar_one_or_none=MagicMock(return_value=None))))
    return redis, db


async def _login(db):
    with pytest.raises(HTTPException) as e:
        await auth.login(SimpleNamespace(), SimpleNamespace(),
                         SimpleNamespace(username="asha", mpin="x", school_id=3,
                                         mfa_code=None, recovery_code=None), db)
    return e.value


FORMER = SimpleNamespace(id=7, mfa_enabled=False, deleted_at="then",
                         is_approved=False, is_active=False)


def test_the_right_mpin_is_told_to_sign_up_again(monkeypatch):
    _, db = _setup(monkeypatch, former=FORMER, mpin_ok=True)
    exc = asyncio.run(_login(db))
    assert exc.status_code == 403
    assert "new school year" in exc.detail and "Request Access" in exc.detail


def test_a_wrong_mpin_learns_nothing_and_counts(monkeypatch):
    redis, db = _setup(monkeypatch, former=FORMER, mpin_ok=False)
    exc = asyncio.run(_login(db))
    assert (exc.status_code, exc.detail) == (401, "Invalid username or MPIN.")
    redis.record_failed_login.assert_awaited_once_with(7, "10.0.0.1")


def test_a_closed_account_can_be_locked_out(monkeypatch):
    _, db = _setup(monkeypatch, former=FORMER, mpin_ok=True, locked=True)
    assert asyncio.run(_login(db)).status_code == 429


def test_an_unknown_username_is_unchanged(monkeypatch):
    _, db = _setup(monkeypatch, former=None, mpin_ok=False)
    exc = asyncio.run(_login(db))
    assert (exc.status_code, exc.detail) == (401, "Invalid username or MPIN.")
