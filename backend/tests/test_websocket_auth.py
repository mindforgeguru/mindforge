"""
Smoke test for the /ws/{user_id} JWT-auth gate added on 2026-05-14.

Verifies that the WebSocket endpoint:
  1. Rejects (closes 1008) when no/empty token is sent.
  2. Rejects a malformed JWT.
  3. Rejects a refresh token (wrong `type` claim).
  4. Rejects a valid access token whose `sub` does not match the URL user_id.
  5. Rejects a valid token whose JTI has been blacklisted (logout / delete).
  6. Rejects when the account fails the DB checks (deleted, unapproved, or
     the token predates an MPIN reset).
  7. ACCEPTS a valid access token whose `sub` matches user_id and is not revoked.

We call websocket_endpoint() directly with a mock WebSocket. No real socket,
no DB, no Redis required — same pattern as test_logout_handler.py.

Run: cd backend && python3 -m pytest tests/test_websocket_auth.py -v
"""

import asyncio
import sys
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock, patch

# ── Stub heavy infra (same shape as test_logout_handler.py) ───────────────────

def _stub(name: str, **attrs) -> ModuleType:
    m = ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules[name] = m
    return m


_stub("asyncpg")
_stub("minio", Minio=MagicMock(), error=ModuleType("minio.error"))
_stub("minio.error", S3Error=Exception)

# Real classes so FastAPI annotation resolution works on Python ≥3.12
_Base = type("Base", (), {"__init_subclass__": classmethod(lambda cls, **kw: None)})
_AsyncSession = type("AsyncSession", (), {})
_stub(
    "app.core.database",
    engine=MagicMock(),
    Base=_Base,
    get_db=MagicMock(),
    AsyncSession=_AsyncSession,
    AsyncSessionLocal=MagicMock(),
)

settings_mock = MagicMock()
settings_mock.JWT_SECRET = "test-secret-for-ws-auth-smoke"
settings_mock.JWT_ALGORITHM = "HS256"
settings_mock.JWT_EXPIRE_MINUTES = 30
settings_mock.JWT_REFRESH_EXPIRE_DAYS = 30
settings_mock.DATABASE_URL = "postgresql+asyncpg://x:x@localhost/x"
settings_mock.REDIS_URL = "redis://localhost"
settings_mock.SENTRY_DSN = ""
settings_mock.BACKEND_CORS_ORIGINS = ["http://localhost"]
settings_mock.MINIO_BUCKET_PROFILES = "profiles"
_stub("app.core.config", settings=settings_mock)

# Redis stub — we'll override is_access_jti_revoked per-test
redis_mock = MagicMock()
redis_mock.is_access_jti_revoked = AsyncMock(return_value=False)
_stub("app.core.redis_client", redis_manager=redis_mock)

# Earlier test files (e.g. test_logout_handler.py) install bare ModuleType
# stubs for heavy 3rd-party packages in sys.modules. Those stubs lack the
# attributes ai_service / pdf_service actually use, so when this file runs
# AFTER them in the same pytest session `from reportlab.platypus import
# HRFlowable` (etc.) explodes. Real packages are pip-installed, so we
# evict the stubs and let Python re-import the real ones lazily on first
# `from … import …`.
for _stale in [k for k in list(sys.modules) if k.split(".")[0] in {
    "reportlab", "firebase_admin",
    "fitz", "PIL",
}]:
    sys.modules.pop(_stale, None)


# ── Now import the real modules under test ────────────────────────────────────
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.security import create_access_token, create_refresh_token  # noqa: E402

POLICY_VIOLATION = 1008


def _fake_ws():
    """A WebSocket double that records close() calls and never blocks."""
    ws = MagicMock()
    ws.close = AsyncMock()
    ws.accept = AsyncMock()
    ws.send_text = AsyncMock()
    # If the endpoint ever reaches the receive loop on an unintended path,
    # raise immediately so the test fails loudly instead of hanging.
    from fastapi import WebSocketDisconnect
    ws.receive = AsyncMock(return_value={"type": "websocket.disconnect", "code": 1000})
    return ws


async def _call_endpoint(token: str, user_id: int, account_ok: bool = True):
    """Invoke the endpoint function with a mock WS and given args."""
    # Import lazily so all stubs are in place
    from main import websocket_endpoint
    ws = _fake_ws()
    # ws_manager is referenced inside the function via module-level import;
    # patch it to a no-op so the success path doesn't try real Redis pubsub.
    with patch("main.ws_manager") as wsm, \
         patch("main._ws_account_allows", AsyncMock(return_value=account_ok)):
        wsm.connect = AsyncMock()
        wsm.disconnect = AsyncMock()
        await websocket_endpoint(websocket=ws, user_id=user_id, token=token)
    return ws


# ── Tests ──────────────────────────────────────────────────────────────────────

def test_malformed_token_is_rejected_with_1008():
    ws = asyncio.run(_call_endpoint(token="not-a-real-jwt", user_id=42))
    ws.close.assert_awaited_once_with(code=POLICY_VIOLATION)


def test_refresh_token_is_rejected_with_1008():
    # A refresh token has type=refresh — must not be usable for WS auth
    refresh = create_refresh_token(data={"sub": "42", "role": "student"})
    ws = asyncio.run(_call_endpoint(token=refresh, user_id=42))
    ws.close.assert_awaited_once_with(code=POLICY_VIOLATION)


def test_token_for_different_user_is_rejected_with_1008():
    # Token mints sub=42, but URL says user_id=43 → cross-user subscription
    token = create_access_token(data={"sub": "42", "role": "student"})
    ws = asyncio.run(_call_endpoint(token=token, user_id=43))
    ws.close.assert_awaited_once_with(code=POLICY_VIOLATION)


def test_revoked_jti_is_rejected_with_1008():
    token = create_access_token(data={"sub": "42", "role": "student"})

    async def _run():
        ws = _fake_ws()
        from main import websocket_endpoint
        # is_access_jti_revoked → True for any JTI this test sees
        with patch("main.ws_manager") as wsm, \
             patch("main.redis_manager") as rm:
            wsm.connect = AsyncMock()
            wsm.disconnect = AsyncMock()
            rm.is_access_jti_revoked = AsyncMock(return_value=True)
            await websocket_endpoint(websocket=ws, user_id=42, token=token)
        return ws

    ws = asyncio.run(_run())
    ws.close.assert_awaited_once_with(code=POLICY_VIOLATION)


def test_valid_matching_token_is_accepted():
    """Happy path: valid access token whose sub matches user_id and JTI is fresh
    → endpoint hands off to ws_manager.connect and never calls websocket.close()
    with 1008. (It WILL exit via WebSocketDisconnect from our receive mock; the
    finally-block calls ws_manager.disconnect, which is fine.)"""
    token = create_access_token(data={"sub": "42", "role": "student"})
    ws = asyncio.run(_call_endpoint(token=token, user_id=42))
    # The auth gate must NOT have closed with 1008.
    for call in ws.close.await_args_list:
        kwargs = call.kwargs or {}
        assert kwargs.get("code") != POLICY_VIOLATION, (
            "Valid token was rejected by the auth gate — this is a regression."
        )


def test_account_that_fails_db_checks_is_rejected_with_1008():
    """A cryptographically valid token for a deleted user, or one issued before
    an MPIN reset, must not open a socket. The DB side is covered end to end by
    tests_integration/test_session_revocation.py."""
    token = create_access_token(data={"sub": "42", "role": "student"})
    ws = asyncio.run(_call_endpoint(token=token, user_id=42, account_ok=False))
    ws.close.assert_awaited_once_with(code=POLICY_VIOLATION)


# ── The account check itself (the tests above replace it with a mock) ─────────

def _account_allows(user, school_active=True) -> bool:
    """Run the real _ws_account_allows against a session that yields `user`."""
    import main
    import sqlalchemy
    from app.core import cache

    result = MagicMock()
    result.scalar_one_or_none = MagicMock(return_value=user)
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)

    class _Session:
        async def __aenter__(self):
            return db

        async def __aexit__(self, *exc):
            return False

    with patch.object(sys.modules["app.core.database"], "AsyncSessionLocal", _Session), \
         patch.object(sqlalchemy, "select", lambda *a, **k: MagicMock()), \
         patch.object(cache, "is_school_active_cached",
                      AsyncMock(return_value=school_active)):
        return asyncio.run(main._ws_account_allows(42, {"iat": 0}))


def _account(**overrides):
    user = MagicMock()
    user.is_approved = True
    user.is_active = True
    user.deleted_at = None
    user.tokens_valid_after = None
    user.school_id = 7
    for k, v in overrides.items():
        setattr(user, k, v)
    return user


def test_account_check_allows_a_live_account():
    assert _account_allows(_account()) is True


def test_account_check_refuses_a_deactivated_account():
    # Found 2026-10-10: a deactivated user kept receiving live events.
    assert _account_allows(_account(is_active=False)) is False


def test_account_check_refuses_an_unapproved_account():
    assert _account_allows(_account(is_approved=False)) is False


def test_account_check_refuses_a_suspended_school():
    # Found 2026-12-18: an open socket kept the school's live events coming.
    assert _account_allows(_account(), school_active=False) is False


def test_account_check_never_gates_the_owner_on_a_school():
    assert _account_allows(_account(school_id=None), school_active=False) is True


# ── Re-check on an open socket ────────────────────────────────────────────────
# The handshake checks ran once. After "end every session" (MPIN change,
# refresh-token theft) or a deactivation, HTTP answered 401 but an open socket
# kept streaming live events. The loop now re-runs the session checks at least
# every WS_RECHECK_SECONDS. Here the interval is 1 ms and each receive takes
# 2 ms, so every wake-up is a timed re-check. Falsified: remove the re-check
# and the first test fails (close never awaited).

async def _run_open_socket(account_results, wakeups=3):
    from fastapi import WebSocketDisconnect
    from main import websocket_endpoint
    token = create_access_token(data={"sub": "42", "role": "student"})
    ws = _fake_ws()

    calls = {"n": 0}

    async def _slow_receive():
        calls["n"] += 1
        if calls["n"] > wakeups:
            raise WebSocketDisconnect()
        await asyncio.sleep(0.002)
        return {"type": "websocket.receive", "text": "ping"}

    ws.receive = _slow_receive
    check = AsyncMock(side_effect=list(account_results))
    with patch("main.ws_manager") as wsm, \
         patch("main.WS_RECHECK_SECONDS", 0.001), \
         patch("main._ws_account_allows", check):
        wsm.connect = AsyncMock()
        wsm.disconnect = AsyncMock()
        await websocket_endpoint(websocket=ws, user_id=42, token=token)
    return ws, check, wsm


def test_open_socket_is_closed_when_the_session_ends():
    # Handshake passes, then the account check fails on the first re-check.
    ws, _, _ = asyncio.run(_run_open_socket([True, False]))
    ws.close.assert_awaited_once_with(code=POLICY_VIOLATION)


def test_open_socket_stays_up_while_the_session_is_live():
    ws, check, wsm = asyncio.run(_run_open_socket([True] * 10))
    ws.close.assert_not_awaited()
    assert check.await_count >= 3  # handshake plus re-checks
    wsm.disconnect.assert_awaited()  # left through the client's disconnect


# ── Frames the app never sends ────────────────────────────────────────────────
# A binary frame made receive_text() raise KeyError('text'): the loop ended
# without closing, leaving a socket that looked open but got no events and
# never triggered the app's reconnect (pentest 2026-12-12).

async def _run_frames(frames):
    from main import websocket_endpoint
    token = create_access_token(data={"sub": "42", "role": "student"})
    ws = _fake_ws()
    ws.receive = AsyncMock(side_effect=list(frames))
    with patch("main.ws_manager") as wsm, \
         patch("main._ws_account_allows", AsyncMock(return_value=True)):
        wsm.connect = AsyncMock()
        wsm.disconnect = AsyncMock()
        await websocket_endpoint(websocket=ws, user_id=42, token=token)
    return ws


def test_binary_frame_is_ignored_and_the_socket_keeps_serving():
    ws = asyncio.run(_run_frames([
        {"type": "websocket.receive", "bytes": b"\x00\xff"},
        {"type": "websocket.receive", "text": "ping"},
        {"type": "websocket.disconnect", "code": 1000},
    ]))
    ws.send_text.assert_awaited_once_with("pong")
    ws.close.assert_not_awaited()


def test_unexpected_error_closes_the_socket():
    ws = asyncio.run(_run_frames([RuntimeError("boom")]))
    ws.close.assert_awaited_once_with(code=1011)
