"""
Security utilities:
- MPIN hashing (bcrypt via passlib)
- JWT creation and verification
- Role-based FastAPI dependency functions
"""

import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.concurrency import run_in_threadpool
import jwt
import bcrypt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_db

bearer_scheme = HTTPBearer(auto_error=False)

# Shared security audit log (see app.routers.auth) — records authorization
# failures so privilege-escalation probing is visible in logs/Sentry.
_security_log = logging.getLogger("mindforge.security")


# ─── MPIN hashing ─────────────────────────────────────────────────────────────

def hash_mpin(mpin: str) -> str:
    """Hash a 6-digit MPIN using bcrypt."""
    return bcrypt.hashpw(mpin.encode(), bcrypt.gensalt()).decode()


def verify_mpin(plain_mpin: str, hashed_mpin: str) -> bool:
    """Verify a plain MPIN against its bcrypt hash.

    A stored value that isn't a bcrypt hash (hand-edited row, a blank) made
    bcrypt raise "Invalid salt" and the sign-in a 500 (pentest 2026-12-12).
    It can never match, so it's a wrong MPIN — after the same bcrypt work, so
    the account's state doesn't show in the timing.
    """
    try:
        return bcrypt.checkpw(plain_mpin.encode(), hashed_mpin.encode())
    except BaseException as exc:
        # bcrypt is Rust: a truncated "$2b$12$..." panics with pyo3's
        # PanicException, a BaseException, so ValueError alone misses it.
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        logging.getLogger(__name__).warning("Stored MPIN hash is not a bcrypt hash")
        bcrypt.checkpw(plain_mpin.encode(), _DUMMY_MPIN_HASH.encode())
        return False


# Hash of a value nobody knows, used purely to spend the same time on a login
# for a username that does not exist as on one that does. Generated per process
# from os.urandom, so it is not a credential and cannot be precomputed. Costs
# one bcrypt (~200 ms) at import.
_DUMMY_MPIN_HASH = hash_mpin(secrets.token_hex(16))


def verify_mpin_constant_time(plain_mpin: str, user) -> bool:
    """Verify an MPIN, doing equal bcrypt work whether or not `user` exists.

    `login()` previously read `if not user or not verify_mpin(...)`. Python
    short-circuits `or`, so an unknown username skipped bcrypt entirely and the
    request returned in ~4 ms against ~240 ms for a real one. Bodies matched, but
    a 61x latency gap answers "does this account exist?" just as well — measured
    on the local stack, 2026-08-19.

    Enumeration is worth closing here specifically because usernames are
    school-issued and guessable, and the accounts belong to children.

    Always hashes. Returns False when `user` is None.
    """
    if user is None:
        verify_mpin(plain_mpin, _DUMMY_MPIN_HASH)
        return False
    return verify_mpin(plain_mpin, user.mpin_hash)


# bcrypt at cost 12 is about a quarter second of CPU. Every caller is an async
# route handler, and calling the functions above directly holds the event loop
# for that long: no other request, and no WebSocket frame, on the worker is
# served while an MPIN is checked. Eight logins at once froze a 2 ms health check
# for two seconds (tests_integration/test_login_does_not_block.py). Handlers use
# these; bcrypt releases the GIL while hashing, so the thread really runs
# alongside the loop.

async def hash_mpin_async(mpin: str) -> str:
    return await run_in_threadpool(hash_mpin, mpin)


async def verify_mpin_async(plain_mpin: str, hashed_mpin: str) -> bool:
    return await run_in_threadpool(verify_mpin, plain_mpin, hashed_mpin)


async def verify_mpin_constant_time_async(plain_mpin: str, user) -> bool:
    return await run_in_threadpool(verify_mpin_constant_time, plain_mpin, user)


# ─── JWT ──────────────────────────────────────────────────────────────────────

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token (short-lived).
    Includes a unique jti so the token can be individually revoked on logout.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta if expires_delta else timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    )
    to_encode.update({
        "exp": expire, "iat": _issued_at(), "type": "access", "jti": str(uuid.uuid4()),
    })
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(data: dict) -> str:
    """Create a signed JWT refresh token (long-lived, 30 days).
    Each token gets a unique jti (JWT ID) so it can be blacklisted after use.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS)
    to_encode.update({
        "exp": expire, "iat": _issued_at(), "type": "refresh", "jti": str(uuid.uuid4()),
    })
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def _issued_at() -> float:
    # Sub-second on purpose: a whole-second iat would let a token minted in the
    # same second as a revocation survive it.
    return datetime.now(timezone.utc).timestamp()


def revoke_all_sessions(user) -> None:
    """End every session `user` has — each token issued before now stops working.

    The caller commits. Use on an MPIN change or reset: a leaked MPIN's sessions
    must not outlive the MPIN.
    """
    user.tokens_valid_after = datetime.now(timezone.utc)
    # The push token too: after an admin's MPIN reset or a stolen refresh
    # token, the old phone's sign-in died but it kept getting the account's
    # notifications (absences, tests, fees) (QA 2026-12-12). The phone that
    # stays signed in re-registers its token (the app's reissued-session path).
    user.fcm_token = None


def issue_session(user) -> dict:
    """A fresh access + refresh pair for `user`, e.g. to keep the caller signed
    in after revoke_all_sessions ended their own session along with the rest."""
    data = {"sub": str(user.id), "role": user.role, "school_id": user.school_id}
    return {
        "access_token": create_access_token(data=data),
        "refresh_token": create_refresh_token(data=data),
        "token_type": "bearer",
    }


def token_predates_revocation(payload: dict, user) -> bool:
    """True when the token was issued before the user's sessions were revoked.

    A token with no iat predates this mechanism, so it counts as issued at 0 and
    is rejected once any revocation has happened.
    """
    if user.tokens_valid_after is None:
        return False
    try:
        issued = float(payload.get("iat") or 0)
    except (TypeError, ValueError):
        issued = 0.0
    return issued < user.tokens_valid_after.timestamp()


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT token. Raises jwt.PyJWTError on failure."""
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


# ─── Current user dependency ──────────────────────────────────────────────────

async def _get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    """Base dependency: validates JWT and returns the active, approved User ORM object."""
    from app.models.user import User  # imported here to avoid circular imports

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # HTTPBearer(auto_error=False) returns None instead of raising 403 when
    # the Authorization header is absent — we normalise that to 401 here.
    if credentials is None:
        raise credentials_exception

    try:
        payload = decode_access_token(credentials.credentials)
        # A refresh token is signed with the same key and carries the same
        # claims, so without this it works as a 30-day access token — and one
        # that logout cannot kill, since refresh JTIs are revoked in a different
        # Redis namespace from the one checked below.
        if payload.get("type") == "refresh":
            raise credentials_exception
        user_id_raw = payload.get("sub")
        if user_id_raw is None:
            raise credentials_exception
        try:
            user_id: int = int(user_id_raw)
        except (ValueError, TypeError):
            raise credentials_exception
        if user_id is None:
            raise credentials_exception
        # Reject tokens that have been explicitly revoked (e.g. user logged out)
        jti = payload.get("jti")
        if jti:
            from app.core.redis_client import redis_manager as _redis
            if await _redis.is_access_jti_revoked(jti):
                raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception

    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if user is None or token_predates_revocation(payload, user):
        raise credentials_exception
    # Login and /auth/refresh both refuse a deactivated account; without the
    # same check here it keeps working on whatever token it already holds.
    # 401 rather than 403 so the client tries a refresh, is refused, and signs
    # out — instead of sitting in a session where every call fails.
    if not user.is_active:
        raise credentials_exception
    if not user.is_approved:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is pending admin approval.",
        )
    # Suspension has to be enforced here, not just at login: the JWT carries a
    # school_id fixed at sign-in, and rotating refresh tokens would otherwise
    # keep a suspended school's sessions alive indefinitely.
    from app.core.tenancy import assert_school_active
    await assert_school_active(user, db)

    # Tag the Sentry scope so any error raised downstream is attributed to
    # this user. No-op when Sentry isn't initialized (no DSN configured).
    try:
        import sentry_sdk
        sentry_sdk.set_user({
            "id": user.id,
            "username": user.username,
            "role": user.role.value,
        })
    except Exception:
        pass

    return user


def _require_role(role: str):
    """Factory that returns a FastAPI dependency enforcing a specific role."""
    async def role_dependency(current_user=Depends(_get_current_user)):
        if current_user.role != role:
            _security_log.warning(
                "Permission denied: user_id=%s role=%s attempted %s-only endpoint",
                current_user.id, current_user.role, role,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access restricted to {role} accounts.",
            )
        return current_user
    return role_dependency


# ─── Public role-based dependencies ───────────────────────────────────────────

get_current_user = _get_current_user
get_current_owner = _require_role("owner")
get_current_teacher = _require_role("teacher")
get_current_student = _require_role("student")
get_current_parent = _require_role("parent")
get_current_admin = _require_role("admin")
