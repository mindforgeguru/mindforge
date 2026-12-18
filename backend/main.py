"""
MIND FORGE — AI Assisted Learning Platform
FastAPI application entry point
"""

from fastapi import (
    FastAPI, WebSocket, WebSocketDisconnect,
    HTTPException, Query, Request,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response, JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from contextlib import asynccontextmanager
import asyncio
import logging

from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from app.core.body_limit import BodySizeLimitMiddleware
from fastapi.exceptions import RequestValidationError
from app.core.error_handlers import (
    db_value_error, encode_error, internal_error, validation_error,
)
from app.core.database import engine, Base
from app.core.redis_client import redis_manager
from app.core.mpin_guard import client_ip
from app.core.security import decode_access_token
from app.core.throttle import (
    GLOBAL_MAX_PER_MINUTE, GLOBAL_WINDOW_SECONDS, is_exempt, throttle_identity,
)
from app.websockets.manager import ws_manager
from app.routers import auth, teacher, student, parent, admin, xp
from app.routers import database_router, feedback, presentations, schools, owner
import app.models  # noqa: F401 — registers all models with Base

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# uvicorn logs every WebSocket handshake with its full path, and the path
# carries the access token. Redact before the first connection can arrive.
from app.core.log_redaction import install_token_redaction  # noqa: E402

install_token_redaction()


# ─── Sentry init ──────────────────────────────────────────────────────────────
# Must run before FastAPI() is created so the FastAPI integration can attach.
# Empty DSN (default in dev) skips init entirely.
if settings.SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    # Scrubber extracted to app.core.sentry_scrub so it is unit-tested
    # (test_sentry_scrub.py) rather than only living behind a live DSN.
    from app.core.sentry_scrub import sentry_privacy_options

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.APP_ENV,
        integrations=[
            StarletteIntegration(transaction_style="endpoint"),
            FastApiIntegration(transaction_style="endpoint"),
        ],
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        **sentry_privacy_options(),
    )
    logger.info(f"Sentry initialized (env={settings.APP_ENV})")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle handler."""
    logger.info("Starting MIND FORGE backend...")
    import subprocess, sys, os
    from sqlalchemy import text
    backend_dir = os.path.dirname(os.path.abspath(__file__))

    # Pre-flight: if DB has tables but no Alembic history (e.g. was bootstrapped
    # by create_all on a previous deployment), stamp to head so Alembic doesn't
    # try to replay every migration on an already-populated database.
    try:
        async with engine.connect() as _conn:
            alembic_tracked = await _conn.scalar(text(
                "SELECT COUNT(*) FROM alembic_version"
            ))
    except Exception:
        alembic_tracked = 0  # table doesn't exist yet

    if not alembic_tracked:
        try:
            async with engine.connect() as _conn:
                users_exist = await _conn.scalar(text(
                    "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = 'public' AND table_name = 'users')"
                ))
        except Exception:
            users_exist = False

        if not users_exist:
            # An empty database: the first migrations alter tables they never
            # create, so make the current tables, then mark it up to date.
            # One worker at a time (alembic/env.py holds the same lock).
            async with engine.begin() as _conn:
                await _conn.execute(text("SELECT pg_advisory_xact_lock(748200301)"))
                await _conn.run_sync(Base.metadata.create_all)
            users_exist = True

        if users_exist:
            logger.info("DB has tables but no Alembic history — stamping to head.")
            stamp = subprocess.run(
                [sys.executable, "-m", "alembic", "stamp", "head"],
                capture_output=True, text=True, cwd=backend_dir,
            )
            logger.info(f"Alembic stamp: {stamp.stdout.strip()}")
            if stamp.returncode != 0:
                logger.warning(f"Alembic stamp warning: {stamp.stderr.strip()}")

    # Run Alembic migrations to apply any pending schema changes
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        capture_output=True, text=True, cwd=backend_dir,
    )
    logger.info(f"Alembic: {result.stdout.strip()}")
    if result.returncode != 0:
        stderr = result.stderr.strip()
        # Ignore race condition: another worker process already applied the migration
        if "Online migration expected to match one row" in stderr:
            logger.info("Alembic: migration already applied by another worker, continuing.")
        else:
            # Starting anyway served a "healthy" app on an old schema, where
            # nobody could sign in. Stop, so the previous version stays up.
            logger.error(f"Alembic migration failed: {stderr}")
            raise RuntimeError("Database migration failed; not starting.")
    else:
        logger.info("Alembic migrations applied.")
    # Create any tables not covered by migrations (idempotent)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables ready.")
    # Seed default admin if not exists. MPIN is read from ADMIN_SEED_MPIN to
    # avoid shipping a known-default credential to production. If the env var
    # is missing or malformed the seed is skipped — surfaces as a clear log
    # warning instead of silently provisioning a weak account.
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy import select, text
    from app.models.user import User, UserRole
    import bcrypt
    seed_mpin = os.environ.get("ADMIN_SEED_MPIN", "").strip()
    if not (seed_mpin.isdigit() and len(seed_mpin) == 6):
        logger.warning(
            "ADMIN_SEED_MPIN not set or not a 6-digit numeric string — "
            "skipping admin seed. Set ADMIN_SEED_MPIN in env to provision."
        )
    else:
        async with AsyncSession(engine) as session:
            result = await session.execute(
                select(User).where(User.username == "admin", User.deleted_at.is_(None))
            )
            if not result.scalar_one_or_none():
                hashed = bcrypt.hashpw(seed_mpin.encode(), bcrypt.gensalt(12)).decode()
                admin_user = User(
                    username="admin", mpin_hash=hashed,
                    role=UserRole.admin, is_active=True, is_approved=True,
                )
                session.add(admin_user)
                await session.commit()
                logger.info("Default admin seeded (username=admin) with ADMIN_SEED_MPIN")

    # Seed the platform owner (school_id NULL) from OWNER_SEED_MPIN, same
    # philosophy as the admin seed: no credential ships in code, skipped with a
    # clear warning if the env var is missing/malformed. The owner is the only
    # role that can create and manage schools.
    owner_mpin = os.environ.get("OWNER_SEED_MPIN", "").strip()
    owner_username = os.environ.get("OWNER_SEED_USERNAME", "chinmay_owner").strip()
    if not (owner_mpin.isdigit() and len(owner_mpin) == 6):
        logger.warning(
            "OWNER_SEED_MPIN not set or not a 6-digit numeric string — "
            "skipping owner seed. Set OWNER_SEED_MPIN in env to provision."
        )
    else:
        async with AsyncSession(engine) as session:
            result = await session.execute(
                select(User).where(
                    User.username == owner_username,
                    User.role == UserRole.owner,
                    User.deleted_at.is_(None),
                )
            )
            if not result.scalar_one_or_none():
                hashed = bcrypt.hashpw(owner_mpin.encode(), bcrypt.gensalt(12)).decode()
                owner_user = User(
                    username=owner_username, mpin_hash=hashed,
                    role=UserRole.owner, school_id=None,
                    is_active=True, is_approved=True,
                )
                session.add(owner_user)
                await session.commit()
                logger.info(
                    "Platform owner seeded (username=%s) with OWNER_SEED_MPIN",
                    owner_username,
                )
    # Initialize Redis connection
    await redis_manager.connect()
    # Start Redis subscriber in background
    import asyncio
    subscriber = asyncio.create_task(redis_manager.start_subscriber(ws_manager))
    # Quizzes and decks a restart cut short: see app/core/stuck_jobs.py
    from app.core.stuck_jobs import sweep_after_startup
    sweeper = asyncio.create_task(sweep_after_startup(engine))
    logger.info("MIND FORGE backend is ready.")
    yield
    logger.info("Shutting down MIND FORGE backend...")
    # Stop the subscriber before closing Redis; it would otherwise treat the
    # closed connection as a drop and try to re-subscribe.
    sweeper.cancel()
    subscriber.cancel()
    try:
        await subscriber
    except asyncio.CancelledError:
        pass
    await redis_manager.disconnect()


# API docs (Swagger UI + ReDoc + openapi.json) are an information-disclosure
# surface — they enumerate every endpoint, parameter, and role. Expose them
# only when APP_ENV is explicitly set to "development".
_dev_mode = settings.APP_ENV == "development"

app = FastAPI(
    title="MIND FORGE API",
    description="AI Assisted Learning Platform — Backend API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if _dev_mode else None,
    redoc_url="/redoc" if _dev_mode else None,
    openapi_url="/openapi.json" if _dev_mode else None,
)

# ─── Security headers ─────────────────────────────────────────────────────────

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds security headers to every response."""
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'none'"
        return response


# ─── Global request throttle ──────────────────────────────────────────────────

class GlobalThrottleMiddleware(BaseHTTPMiddleware):
    """A blast-radius cap on runaway or scripted clients.

    nginx.conf has a 120 r/m API zone, but nginx is compose-only — production
    runs start.sh on :8000 behind Railway's edge, so that zone never loads. See
    app/core/throttle.py for the reasoning; the short version is that this
    travels with the app and the nginx rule does not.

    Not a security control. Login, register and AI generation keep their own
    much stricter per-route limits.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if is_exempt(path) or request.method == "OPTIONS":
            # Preflights are browser-generated and cost nothing to serve;
            # counting them would throttle a page that is behaving normally.
            return await call_next(request)

        # Identify the caller. A malformed or expired token is not this
        # middleware's problem — the endpoint's own dependency will reject it —
        # so any decode failure just falls back to the IP bucket.
        user_id = None
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            try:
                sub = decode_access_token(auth[7:]).get("sub")
                user_id = int(sub) if sub is not None else None
            except Exception:
                user_id = None

        # client_ip, not request.client.host: behind Railway's edge the TCP
        # peer is the proxy, so every signed-out request on the platform
        # (sign-ins, the school list, every avatar) shared one 300/min bucket.
        ip = client_ip(request)
        key = throttle_identity(user_id, None if ip == "unknown" else ip)
        if await redis_manager.rate_limit(
            key, GLOBAL_MAX_PER_MINUTE, GLOBAL_WINDOW_SECONDS
        ):
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please slow down and retry."},
                headers={"Retry-After": str(GLOBAL_WINDOW_SECONDS)},
            )

        return await call_next(request)


# ─── CORS ─────────────────────────────────────────────────────────────────────
# CORS must be added before SecurityHeadersMiddleware so that preflight OPTIONS
# responses also carry the security headers.
#
# Starlette applies middleware in reverse registration order, so the last one
# added is outermost. The throttle is registered *first* — making it innermost —
# so its 429 travels back out through SecurityHeadersMiddleware and picks up the
# same four headers as every other response.
#
# Registering it last instead was the obvious-looking arrangement and is wrong:
# the 429 short-circuits above the header middleware and ships bare. That was
# caught by curling a throttled response, not by the test suite, which does not
# exercise the assembled middleware stack.
# Innermost of all, so its 413 also gets the security and CORS headers.
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(GlobalThrottleMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Browsers hide non-standard response headers from the page unless listed.
    expose_headers=["X-Session-Ended"],
)


# ─── CORS-aware 500 handler ───────────────────────────────────────────────────
# An unhandled exception is turned into a 500 by Starlette's ServerErrorMiddleware,
# which sits *outside* CORSMiddleware — so that 500 ships without any
# Access-Control-Allow-Origin header. A browser then can't read the response and
# surfaces a generic "XMLHttpRequest onError" / connection error, hiding the real
# server fault (this is exactly what masked a failing upload). Handling Exception
# here lets us attach the CORS headers ourselves so the web client sees a real
# 500 with a JSON body instead of an opaque network error. HTTPExceptions are
# unaffected — they're handled inside CORSMiddleware and already get the headers.
# A value the database refuses as too long or out of range is a 422, not a 500
# (both handlers live in app.core.error_handlers), and a 422 that echoes a NaN
# can still be sent.
app.add_exception_handler(Exception, internal_error)
app.add_exception_handler(DBAPIError, db_value_error)
app.add_exception_handler(UnicodeEncodeError, encode_error)
app.add_exception_handler(RequestValidationError, validation_error)

# ─── Routers ──────────────────────────────────────────────────────────────────
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(schools.router, prefix="/api/schools", tags=["Schools"])
app.include_router(owner.router, prefix="/api/owner", tags=["Owner"])
app.include_router(teacher.router, prefix="/api/teacher", tags=["Teacher"])
app.include_router(student.router, prefix="/api/student", tags=["Student"])
app.include_router(parent.router, prefix="/api/parent", tags=["Parent"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])
app.include_router(database_router.router, prefix="/api/teacher/database", tags=["Teacher Database"])
app.include_router(xp.router, prefix="/api/xp", tags=["XP"])
app.include_router(feedback.router, prefix="/api/feedback", tags=["Feedback"])
app.include_router(presentations.router, prefix="/api/presentations", tags=["Auto Presentations"])


# ─── WebSocket endpoint ───────────────────────────────────────────────────────
async def _ws_account_allows(user_id: int, payload: dict) -> bool:
    """The account checks the HTTP dependency makes on every request.

    The socket authenticates on its own, so without these a deleted or
    deactivated user, or a session ended by an MPIN reset, keeps receiving live
    events for the rest of the token's lifetime.
    """
    from sqlalchemy import select
    from app.core.database import AsyncSessionLocal
    from app.core.security import token_predates_revocation
    from app.models.user import User

    from app.core.cache import is_school_active_cached

    async with AsyncSessionLocal() as db:
        user = (await db.execute(
            select(User).where(User.id == user_id, User.deleted_at.is_(None))
        )).scalar_one_or_none()
        if (
            user is None
            or not user.is_approved
            or not user.is_active
            or token_predates_revocation(payload, user)
        ):
            return False
        # A suspended school, as the HTTP dependency checks per request:
        # without it an open socket kept getting the school's live events
        # after suspension (2026-12-18). The owner has no school.
        if user.school_id is not None and not await is_school_active_cached(
                user.school_id, db):
            return False
    return True


WS_RECHECK_SECONDS = 30


async def _ws_session_still_valid(user_id: int, payload: dict) -> bool:
    """The handshake's session checks, for a socket that is already open."""
    jti = payload.get("jti")
    if jti and await redis_manager.is_access_jti_revoked(jti):
        return False
    return await _ws_account_allows(user_id, payload)


@app.websocket("/ws/{user_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    user_id: int,
    token: str = Query(...),
):
    """
    WebSocket endpoint for real-time events.

    Authentication: the client MUST pass its current access token as a
    `?token=` query string. We validate the JWT, confirm the `sub` claim
    matches the URL user_id (preventing cross-user subscription), and
    reject revoked tokens (logout/account-delete blacklists the JTI).
    Cookies/headers can't be set on WebSocket handshakes in browsers,
    so query string is the standard place for the token.
    """
    from app.core.security import decode_access_token
    from jwt import PyJWTError

    # 1008 = Policy Violation. Closing here means handshake never completes.
    POLICY_VIOLATION = 1008

    try:
        payload = decode_access_token(token)
    except PyJWTError:
        await websocket.close(code=POLICY_VIOLATION)
        return

    if payload.get("type") == "refresh":
        await websocket.close(code=POLICY_VIOLATION)
        return

    try:
        token_user_id = int(payload.get("sub", -1))
    except (TypeError, ValueError):
        await websocket.close(code=POLICY_VIOLATION)
        return

    if token_user_id != user_id:
        await websocket.close(code=POLICY_VIOLATION)
        return

    jti = payload.get("jti")
    if jti and await redis_manager.is_access_jti_revoked(jti):
        await websocket.close(code=POLICY_VIOLATION)
        return

    if not await _ws_account_allows(user_id, payload):
        await websocket.close(code=POLICY_VIOLATION)
        return

    await ws_manager.connect(websocket, user_id)
    try:
        next_check = asyncio.get_running_loop().time() + WS_RECHECK_SECONDS
        while True:
            # Keep connection alive; receive any client-side pings. The
            # timeout makes the loop wake even when a client never sends.
            # receive(), not receive_text(): a binary frame made receive_text()
            # raise KeyError('text'), the loop ended, and the socket was left
            # open but dead, so the client never got events or reconnected
            # (pentest 2026-12-12). Non-text frames are ignored.
            try:
                message = await asyncio.wait_for(
                    websocket.receive(), timeout=WS_RECHECK_SECONDS)
            except asyncio.TimeoutError:
                message = None
            if message is not None and message["type"] == "websocket.disconnect":
                raise WebSocketDisconnect(message.get("code", 1000))
            data = message.get("text") if message is not None else None
            # The handshake checks ran once; an open socket outlived them.
            # After "end every session" (MPIN change, refresh-token theft) or
            # a deactivation, the old token got 401 over HTTP but the socket
            # kept streaming live events. Re-check at least every
            # WS_RECHECK_SECONDS and close the socket when the session is over.
            # Plain token expiry is not a reason: the app keeps its socket
            # across refreshes and reconnects with a fresh token on close.
            now = asyncio.get_running_loop().time()
            if now >= next_check:
                next_check = now + WS_RECHECK_SECONDS
                if not await _ws_session_still_valid(user_id, payload):
                    await websocket.close(code=POLICY_VIOLATION)
                    break
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"WebSocket error for user {user_id}: {e}")
        # Close it, so the client sees the end and reconnects instead of
        # holding a socket nobody serves.
        try:
            await websocket.close(code=1011)
        except Exception:  # noqa: BLE001 — already closed
            pass
    finally:
        await ws_manager.disconnect(websocket, user_id)


# ─── Health check ─────────────────────────────────────────────────────────────
@app.get("/api/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "app": "MIND FORGE"}


# ─── Media proxy ──────────────────────────────────────────────────────────────
@app.get("/api/media/{bucket}/{key:path}", tags=["Media"])
async def serve_media(bucket: str, key: str):
    """
    Proxy a file from MinIO through the backend.
    Used for profile pictures so URLs never contain internal MinIO hostnames.
    Only allows the profiles bucket to prevent arbitrary bucket access.
    """
    from app.services import storage_service
    from minio.error import S3Error

    ALLOWED_BUCKETS = {settings.MINIO_BUCKET_PROFILES}
    if bucket not in ALLOWED_BUCKETS:
        raise HTTPException(status_code=403, detail="Access denied")
    # An empty or folder-like key isn't a file; the MinIO client raised
    # ValueError on "" (an unhandled 500) instead of a not-found.
    if not key or key.endswith("/"):
        raise HTTPException(status_code=404, detail="File not found")

    try:
        # Off the event loop: the MinIO client blocks (2026-12-17).
        response = await asyncio.to_thread(
            lambda: storage_service._get_client().get_object(bucket, key))
        content_type = response.headers.get("content-type", "image/jpeg")
        return StreamingResponse(response, media_type=content_type)
    except (S3Error, ValueError):
        raise HTTPException(status_code=404, detail="File not found")
