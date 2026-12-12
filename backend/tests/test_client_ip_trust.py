"""X-Forwarded-For is believed only from our own proxy.

Pentest 2026-12-12: with the backend reached directly, a caller sent a new
made-up X-Forwarded-For on every guess. `client_ip` took it as the address, so
the per-address MPIN lock (5 tries) and the per-address login rate limit never
fired: 40 wrong MPINs in a row, then the right one signed in.
"""

from unittest.mock import patch

import pytest
from pydantic import ValidationError
from starlette.requests import Request

from app.core.mpin_guard import client_ip
from app.schemas.fees import FeePaymentCreate, FeePaymentUpdate

PRIVATE = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10",
           "127.0.0.0/8", "::1/128", "fc00::/7"]


def _req(peer, xff=None):
    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    return Request({"type": "http", "headers": headers,
                    "client": (peer, 5000) if peer else None})


@pytest.fixture
def default_cidrs():
    with patch("app.core.mpin_guard.settings.TRUSTED_PROXY_CIDRS", PRIVATE):
        yield


def test_direct_caller_cannot_choose_its_address(default_cidrs):
    assert client_ip(_req("203.0.113.9", "1.2.3.4")) == "203.0.113.9"


def test_rightmost_entry_from_our_proxy(default_cidrs):
    # Railway's edge / nginx connect from a private address and write the last entry.
    assert client_ip(_req("100.64.3.7", "1.2.3.4, 198.51.100.4")) == "198.51.100.4"
    assert client_ip(_req("10.0.0.5", "198.51.100.4")) == "198.51.100.4"


def test_no_header_uses_peer(default_cidrs):
    assert client_ip(_req("10.0.0.5")) == "10.0.0.5"
    assert client_ip(_req("10.0.0.5", " , ")) == "10.0.0.5"


def test_no_peer_is_unknown(default_cidrs):
    assert client_ip(_req(None, "1.2.3.4")) == "unknown"


def test_empty_list_never_reads_header():
    with patch("app.core.mpin_guard.settings.TRUSTED_PROXY_CIDRS", []):
        assert client_ip(_req("192.168.65.1", "1.2.3.4")) == "192.168.65.1"


def test_bad_cidr_entry_is_skipped():
    with patch("app.core.mpin_guard.settings.TRUSTED_PROXY_CIDRS", ["nonsense", "10.0.0.0/8"]):
        assert client_ip(_req("10.1.1.1", "198.51.100.4")) == "198.51.100.4"


@pytest.mark.parametrize("amount", [0.001, 0.009, 0])
def test_payment_below_one_paisa_refused(amount):
    with pytest.raises(ValidationError):
        FeePaymentCreate(student_id=1, amount=amount)
    with pytest.raises(ValidationError):
        FeePaymentUpdate(amount=amount)


def test_one_paisa_payment_allowed():
    assert FeePaymentCreate(student_id=1, amount=0.01).amount == 0.01


# ── Global throttle: signed-out callers keyed by the real client ─────────────
# Pentest 2026-12-12: the global 300/min throttle keyed signed-out requests by
# request.client.host. Behind Railway's edge that is the proxy, so 300 avatar
# loads from 250 different users 429'd every sign-in and the school list.

import asyncio  # noqa: E402
from unittest.mock import AsyncMock  # noqa: E402


def _import_main():
    from app.core.config import settings
    settings.SENTRY_DSN = ""
    settings.BACKEND_CORS_ORIGINS = ["http://localhost"]
    import main
    return main


def _throttle_key(peer, xff=None, cidrs=PRIVATE):
    main = _import_main()
    keys = []

    async def rate_limit(key, *a, **k):
        keys.append(key)
        return False

    req = Request({"type": "http", "method": "GET", "path": "/api/schools",
                   "headers": [(b"x-forwarded-for", xff.encode())] if xff else [],
                   "client": (peer, 5000), "query_string": b""})
    mw = main.GlobalThrottleMiddleware(app=None)
    with patch("app.core.mpin_guard.settings.TRUSTED_PROXY_CIDRS", cidrs), \
         patch.object(main.redis_manager, "rate_limit", side_effect=rate_limit):
        asyncio.run(mw.dispatch(req, AsyncMock(return_value="ok")))
    return keys[0]


def test_signed_out_users_behind_proxy_get_their_own_bucket():
    a = _throttle_key("100.64.0.2", "203.0.113.5")
    b = _throttle_key("100.64.0.2", "203.0.113.6")
    assert a != b
    assert a.endswith("203.0.113.5")


def test_direct_caller_cannot_spread_over_buckets():
    assert _throttle_key("198.51.100.9", "203.0.113.5") == \
        _throttle_key("198.51.100.9", "203.0.113.6")
