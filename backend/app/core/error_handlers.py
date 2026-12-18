"""
The app's own error responses: a 500, a database value error, and a 422.

Which database errors are the client's fault:

Postgres refuses a value that breaks a column's own rules — too long for its
VARCHAR, too big for its NUMERIC, not valid JSON, failing a CHECK — with a
SQLSTATE in class 22 (data exception) or 23514 (check violation). Those are
bad input, answered 422; a unique-key violation (23505) is a 409, the row
already existing; every other database error is still a 500. The
request schemas should catch such values first (app.schemas.bounds); this is
the net for any field they miss.

A 422 from request validation echoes the rejected input. When that input is a
NaN or Infinity — which JSON parsing accepts and a float field then refuses —
the stock handler cannot encode its own answer and the request ends as a 500,
so non-finite numbers are echoed as text.
"""

import logging
import math
from typing import Any, Optional

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from app.core.text_clean import drop_unstorable

logger = logging.getLogger("main")

INVALID_VALUE_DETAIL = "A value is too long or out of range."
# SQLSTATE 22021: Postgres can't store the text, nearly always a pasted NUL
# character. It used to get the "too long" message, which sent people trimming
# text that was short enough. 22P05 is the same inside a JSON column.
BAD_CHARACTER_DETAIL = (
    "The text contains a character that can't be saved. "
    "Retype it rather than pasting it."
)


# Python's words for half a surrogate pair: an emoji cut in two.
_HALF_EMOJI = "surrogates not allowed"


def sqlstate(exc: BaseException) -> Optional[str]:
    orig = getattr(exc, "orig", None)
    return getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)


def is_invalid_value(exc: BaseException) -> bool:
    code = sqlstate(exc) or ""
    return code.startswith("22") or code == "23514"


def is_duplicate(exc: BaseException) -> bool:
    """A unique-key violation: the row already exists. Nearly always two
    requests creating the same thing at once (a double tap, two people)."""
    return sqlstate(exc) == "23505"


DUPLICATE_DETAIL = "That already exists — it may have just been saved."


def _cors_headers(request: Request) -> dict[str, str]:
    headers: dict[str, str] = {}
    origin = request.headers.get("origin")
    if origin and origin in settings.BACKEND_CORS_ORIGINS:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
        headers["Vary"] = "Origin"
    return headers


async def internal_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "Unhandled error on %s %s", request.method, request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
        headers=_cors_headers(request),
    )


async def db_value_error(request: Request, exc: DBAPIError) -> JSONResponse:
    if is_duplicate(exc):
        logger.warning(
            "Refused a duplicate on %s %s (SQLSTATE 23505)", request.method, request.url.path,
        )
        return JSONResponse(
            status_code=409,
            content={"detail": DUPLICATE_DETAIL},
            headers=_cors_headers(request),
        )
    if not is_invalid_value(exc):
        return await internal_error(request, exc)
    logger.warning(
        "Refused an out-of-range value on %s %s (SQLSTATE %s)",
        request.method, request.url.path, sqlstate(exc),
    )
    # asyncpg reports half an emoji as a generic 22000, so go by its words too.
    bad_character = (sqlstate(exc) in ("22021", "22P05")
                     or _HALF_EMOJI in str(getattr(exc, "orig", "")))
    detail = BAD_CHARACTER_DETAIL if bad_character else INVALID_VALUE_DETAIL
    return JSONResponse(
        status_code=422,
        content={"detail": detail},
        headers=_cors_headers(request),
    )


async def encode_error(request: Request, exc: UnicodeEncodeError) -> JSONResponse:
    """Half an emoji in the request, sent on to Redis or the database. Sign-in
    answered 500 to one (2026-12-18). Any other encoding failure is our bug."""
    if exc.reason != _HALF_EMOJI:
        return await internal_error(request, exc)
    logger.warning("Refused half an emoji on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=422,
        content={"detail": BAD_CHARACTER_DETAIL},
        headers=_cors_headers(request),
    )


def _finite(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    return value


_SECRET_FIELD_PARTS = ("mpin", "password", "token", "secret", "otp")


def _redact_secrets(errors: list) -> list:
    """FastAPI echoes each rejected value as "input"; for an MPIN that put the
    PIN just typed into the reply, where logs and crash reports can keep it
    (QA 2026-12-16). The message still says what was wrong."""
    def secret(name) -> bool:
        return any(k in str(name).lower() for k in _SECRET_FIELD_PARTS)

    def scrub(value):
        # A missing field's "input" is the whole body ({"mpin": ...} when the
        # username was left out), so secrets are masked at any depth.
        if isinstance(value, dict):
            return {k: ("***" if secret(k) else scrub(v)) for k, v in value.items()}
        if isinstance(value, list):
            return [scrub(v) for v in value]
        return value

    out = []
    for err in errors:
        if "input" in err:
            if any(secret(part) for part in err.get("loc", ())):
                err = {**err, "input": "***"}
            else:
                err = {**err, "input": scrub(err["input"])}
        out.append(err)
    return out


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # The rejected value is echoed back, and half an emoji in it can't be
    # encoded: writing the 422 crashed into a 500, on any form (2026-12-18).
    detail = _finite(jsonable_encoder(_redact_secrets(exc.errors())))
    return JSONResponse(status_code=422, content={"detail": drop_unstorable(detail)})
