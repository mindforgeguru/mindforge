"""Turning off two-step follows the sign-in rules (QA 2026-12-12).

A wrong code there wasn't counted, so someone with an unlocked session and the
MPIN could guess every code; and a code already used to sign in worked again.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.routers import auth


def _user():
    return SimpleNamespace(id=7, role=next(iter(auth._MFA_ROLES)), mfa_enabled=True,
                           mfa_secret="S", mfa_recovery_codes=["h"])


def _call(payload, *, step=1, fresh=True, recovery_ok=False):
    user, db = _user(), MagicMock()
    db.refresh = AsyncMock(); db.commit = AsyncMock()
    redis = MagicMock()
    redis.consume_idempotency_key = AsyncMock(return_value=fresh)
    redis.record_failed_login = AsyncMock()
    with patch.object(auth, "mpin_matches", AsyncMock(return_value=True)), \
         patch.object(auth, "matched_step", MagicMock(return_value=step)), \
         patch.object(auth, "consume_recovery_code",
                      MagicMock(return_value=(recovery_ok, []))), \
         patch.object(auth, "client_ip", MagicMock(return_value="1.2.3.4")), \
         patch.object(auth, "redis_manager", redis):
        try:
            result = asyncio.run(auth.mfa_disable(
                SimpleNamespace(mpin="1", **payload), MagicMock(), db, user))
        except HTTPException as exc:
            result = exc
    return result, user, redis


def test_a_fresh_code_turns_it_off():
    result, user, redis = _call({"code": "123456", "recovery_code": None})
    assert result == {"enabled": False} and user.mfa_enabled is False
    redis.record_failed_login.assert_not_awaited()


def test_a_wrong_code_counts_towards_the_lockout():
    result, user, redis = _call({"code": "000000", "recovery_code": None}, step=None)
    assert isinstance(result, HTTPException) and result.status_code == 401
    assert user.mfa_enabled is True
    redis.record_failed_login.assert_awaited_once_with(7, "1.2.3.4")


def test_a_code_already_used_is_refused():
    result, user, redis = _call({"code": "123456", "recovery_code": None}, fresh=False)
    assert isinstance(result, HTTPException) and user.mfa_enabled is True
    redis.record_failed_login.assert_awaited_once()


@pytest.mark.parametrize("ok", [True, False])
def test_recovery_code(ok):
    result, user, redis = _call({"code": None, "recovery_code": "AAAA"}, recovery_ok=ok)
    assert (user.mfa_enabled is False) == ok
    assert redis.record_failed_login.await_count == (0 if ok else 1)
