"""
Authentication router:
- POST /auth/register  — create a pending user (awaits admin approval)
- POST /auth/login     — validate credentials, return JWT
- POST /auth/refresh   — exchange refresh token for new access token
- GET  /auth/me        — return current user info
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from jwt import PyJWTError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, func as sa_func, update as sa_update, select
from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.core.config import settings
from app.core.security import (
    hash_mpin_async, verify_mpin_constant_time_async,
    create_access_token, create_refresh_token,
    decode_access_token, get_current_user, revoke_all_sessions,
    token_predates_revocation,
)
from app.models.academic_year import AcademicYear
from app.models.school import School
from app.models.user import User, StudentProfile, TeacherProfile, UserRole
from app.schemas.user import (
    FcmTokenUpdate,
    UserRegisterRequest, UserLoginRequest, TokenResponse,
    RefreshRequest, RefreshResponse, UserResponse, MfaCodeRequest, MfaDisableRequest,
)
from app.core.redis_client import redis_manager
from app.core.account_state import (
    login_block_reason,
    login_block_response,
    self_delete_block_reason,
    self_delete_block_response,
)
from app.core.security_events import note_failed_login
from app.core.username_guard import username_taken
from app.core.username_identity import clean_username, confusable_skeleton
from app.core.mfa import consume_recovery_code
from app.core.mpin_guard import client_ip, mpin_matches
from app.core.school_subjects import checked_teachable
from app.core.totp import (
    ALLOWED_DRIFT_STEPS, STEP_SECONDS, generate_secret, matched_step, provisioning_uri, verify_totp,
)
from app.core.mfa import generate_recovery_codes
from app.core.cache import is_school_active_cached
from app.services import storage_service


# A refresh token replayed within this many seconds of its rotation is a
# retry (lost response, double refresh), not theft.
REFRESH_REUSE_GRACE_SECONDS = 30

router = APIRouter()

# Security audit log. Failed logins, lockouts and rejected accounts are emitted
# here (WARNING) so brute-force / abuse is visible in logs and Sentry breadcrumbs
# rather than silently absorbed by the Redis lockout counter.
logger = logging.getLogger("mindforge.security")
# Same sink; named separately at the MFA call sites to make the audit
# intent explicit when reading them.
_security_audit = logger


# ── School resolution ─────────────────────────────────────────────────────────

async def _resolve_school(
    db: AsyncSession, school_id: Optional[int]
) -> School:
    """Resolve the active school a login/registration is scoped to.

    - If ``school_id`` is given, it must be an existing *active* school.
    - If omitted, we fall back to the sole active school when exactly one
      exists (keeps single-school deployments working before the picker ships);
      otherwise the caller must choose one (400).

    Returns the School row so callers can use both its id and name.
    """
    if school_id is not None:
        result = await db.execute(
            select(School).where(
                School.id == school_id, School.is_active.is_(True)
            )
        )
        school = result.scalar_one_or_none()
        if school is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected school was not found or is inactive.",
            )
        return school

    result = await db.execute(select(School).where(School.is_active.is_(True)))
    schools = result.scalars().all()
    if len(schools) == 1:
        return schools[0]
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Please select your school.",
    )

# ── Cookie helpers ────────────────────────────────────────────────────────────

_COOKIE_NAME = "session"
_COOKIE_MAX_AGE = settings.JWT_EXPIRE_MINUTES * 60


def _set_session_cookie(response: Response, access_token: str) -> None:
    """Set a Secure HttpOnly SameSite=Strict cookie for web browser clients."""
    response.set_cookie(
        key=_COOKIE_NAME,
        value=access_token,
        max_age=_COOKIE_MAX_AGE,
        path="/api",
        httponly=True,
        secure=True,
        samesite="strict",
    )


def _clear_session_cookie(response: Response) -> None:
    """Expire the session cookie (used on logout)."""
    response.delete_cookie(key=_COOKIE_NAME, path="/api", httponly=True, secure=True, samesite="strict")


def _get_client_ip(request: Request) -> str:
    """Best-effort real client IP for rate limiting / audit logging (see
    app.core.mpin_guard.client_ip)."""
    return client_ip(request)


def _registration_conflict() -> HTTPException:
    """The reply when the database refuses a registration the checks let through.

    Deliberately vague: a precise error would let someone probe which
    accounts are registered.
    """
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            "Registration could not be completed with the details "
            "provided. Please contact the school admin if this is "
            "unexpected."
        ),
    )


# A class signing up together shares the school Wi-Fi's one public IP, so a
# flat 5/min cap turned most of them away (#38). Refused attempts — conflicts,
# validation errors: the signal of someone probing for registered phone
# numbers — keep the tight cap; registrations overall get room for a class.
_REGISTER_WINDOW_SECONDS = 60
_REGISTER_MAX_PER_IP = 60
_REGISTER_MAX_REFUSED_PER_IP = 5


def _too_many_registrations() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many registration attempts. Please wait 60 seconds.",
        headers={"Retry-After": str(_REGISTER_WINDOW_SECONDS)},
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    request: Request,
    payload: UserRegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Register a new user. Account is created in pending state (is_approved=False).
    Admin must approve before the user can log in.
    """
    ip = _get_client_ip(request)
    refused_key = f"rate_limit:register_refused:{ip}"
    refused = await redis_manager.get_cache(refused_key)
    if refused is not None and int(refused) >= _REGISTER_MAX_REFUSED_PER_IP:
        raise _too_many_registrations()
    if await redis_manager.rate_limit(
        f"rate_limit:register:{ip}",
        max_attempts=_REGISTER_MAX_PER_IP,
        window_seconds=_REGISTER_WINDOW_SECONDS,
    ):
        raise _too_many_registrations()
    try:
        return await _register(request, payload, db)
    except HTTPException as exc:
        if 400 <= exc.status_code < 500:
            await redis_manager.rate_limit(
                refused_key,
                max_attempts=_REGISTER_MAX_REFUSED_PER_IP,
                window_seconds=_REGISTER_WINDOW_SECONDS,
            )
        raise


PENDING_FULL_DETAIL = (
    "This school has too many sign-up requests waiting for approval. "
    "Please ask the school to review them, then try again."
)


async def _account_closed_with_year(
    db: AsyncSession, school_id: int, username: str,
) -> Optional[User]:
    """The account this username had until the school started a new year.

    Closing a year stamps every account's deleted_at with the year's ended_at.
    An account the admin deleted has its own time and isn't found here, so
    nothing says it ever existed.
    """
    return (await db.execute(
        select(User)
        .join(AcademicYear, and_(
            AcademicYear.school_id == User.school_id,
            AcademicYear.ended_at == User.deleted_at,
        ))
        .where(User.username == username, User.school_id == school_id)
        .order_by(User.deleted_at.desc())
        .limit(1)
    )).scalars().first()


async def _refuse_when_pending_full(db: AsyncSession, school, payload) -> None:
    """409 when this sign-up would take the school past PENDING_SIGNUPS_CAP.

    A student who names a parent not yet in the school adds two pending
    accounts. The school row is locked so sign-ups arriving together can't
    all pass the count; it is released when the sign-up commits.
    """
    offered = (await db.execute(
        select(School.grades_offered).where(School.id == school.id).with_for_update()
    )).scalar_one()
    # Re-checked under the lock: the admin may have just dropped this grade
    # (they take the same lock), which would leave the student in no grade.
    if (payload.role == "student" and payload.grade is not None
            and offered is not None and payload.grade not in offered):
        raise HTTPException(
            status_code=422,
            detail=f"{school.name} doesn't have a Grade {payload.grade}.",
        )
    pending = (await db.execute(
        select(sa_func.count()).select_from(User).where(
            User.school_id == school.id,
            User.is_approved == False,  # noqa: E712
            User.deleted_at.is_(None),
            User.role != UserRole.admin,
        )
    )).scalar_one()
    adding = 1
    if payload.role == "student" and payload.parent_username:
        parent_exists = (await db.execute(
            select(User.id).where(
                User.school_id == school.id,
                User.username == payload.parent_username.strip(),
                User.deleted_at.is_(None),
            ).limit(1)
        )).scalar_one_or_none()
        if parent_exists is None:
            adding = 2
    if pending + adding > settings.PENDING_SIGNUPS_CAP:
        logger.warning("Sign-up refused: school %s has %s pending (cap %s)",
                       school.id, pending, settings.PENDING_SIGNUPS_CAP)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=PENDING_FULL_DETAIL)


async def _register(
    request: Request, payload: UserRegisterRequest, db: AsyncSession,
):

    # Resolve which school this account belongs to (from the picker). Everything
    # below — username uniqueness, parent linking — is scoped to it.
    school = await _resolve_school(db, payload.school_id)
    if (payload.role == "student" and payload.grade is not None
            and payload.grade not in school.grades_offered):
        raise HTTPException(
            status_code=422,
            detail=f"{school.name} doesn't have a Grade {payload.grade}.",
        )
    teachable: list = []
    if payload.role == "teacher":
        try:
            teachable = checked_teachable(school.subjects, payload.teachable_subjects)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

    # Resolve the current academic year *for this school*. Without the
    # school_id filter this matches every school's current year, and
    # scalar_one_or_none() raises MultipleResultsFound (500) as soon as a
    # second school has one — breaking all registration. Every other
    # AcademicYear query (admin.py) is already school-scoped.
    year_result = await db.execute(
        select(AcademicYear).where(
            AcademicYear.is_current == True,
            AcademicYear.school_id == school.id,
        )
    )
    current_year = year_result.scalar_one_or_none()

    # No current year means the school hasn't been set up for a term yet — the
    # admin's Academic Year screen says "Users cannot register until a year is
    # started". Enforce that here: an account with academic_year_id NULL falls
    # outside every year-scoped list (#1 in the real-user test log).
    if current_year is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Registration isn't open yet — the school hasn't started an "
                "academic year. Please contact the school admin."
            ),
        )

    await _refuse_when_pending_full(db, school, payload)

    # Check username uniqueness *within the school*. We keep this error specific
    # (the chosen username is not PII; users expect clear "already taken"
    # feedback at signup) — but pair it with the rate limit above so it can't be
    # used to enumerate usernames quickly.
    # Uniqueness is confusable-aware: a handle that differs from an existing one
    # only by case or a cross-script look-alike (e.g. Cyrillic а vs ASCII a) is
    # refused, so it can't be registered to impersonate a real user (J-03/K-21).
    # The DB's exact (school_id, username) unique index still guards exact dups
    # (incl. a race); this adds the case/Unicode folding the index can't.
    new_skeleton = confusable_skeleton(payload.username)
    existing_names = (await db.execute(
        select(User.username).where(
            User.school_id == school.id,
            User.deleted_at.is_(None),
        )
    )).scalars().all()
    if any(confusable_skeleton(name) == new_skeleton for name in existing_names):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already taken.",
        )

    if payload.role == "teacher" and not payload.teachable_subjects:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Choose at least one subject you teach.",
        )

    # Phone is required for student and teacher
    if payload.role in ("student", "teacher") and not payload.phone:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Phone number is required for student and teacher accounts.",
        )

    # A linked parent account is mandatory for every student. Without a parent
    # in place, no one can ever delete the student's account (students can't
    # self-delete; only the parent or an admin can). The frontend enforces this
    # but we double-gate here for any direct API caller.
    if payload.role == "student" and not (
        payload.parent_username and payload.parent_username.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A parent username is required to register a student account.",
        )

    # Phone numbers are not unique: siblings commonly register with a parent's
    # phone, and the number is only a contact detail (migration 043).

    user = User(
        username=payload.username,
        mpin_hash=await hash_mpin_async(payload.mpin),
        role=payload.role,
        school_id=school.id,
        is_active=True,
        is_approved=False,  # Pending admin approval
        academic_year_id=current_year.id,
        phone=payload.phone or None,
        email=payload.email or None,
    )
    db.add(user)
    try:
        await db.flush()  # Get the generated user.id
    except IntegrityError:
        await db.rollback()
        raise _registration_conflict()

    # If registering as teacher, create a TeacherProfile with teachable subjects
    if payload.role == "teacher":
        teacher_profile = TeacherProfile(
            user_id=user.id,
            teachable_subjects=teachable,
            school_id=school.id,
        )
        db.add(teacher_profile)

    # If registering as student, create a StudentProfile with grade and subjects
    if payload.role == "student":
        parent_user_id = None
        if payload.parent_username:
            # A distinct parent MPIN is required for student registration. Two
            # purposes: (1) when the parent doesn't yet exist, this is the MPIN
            # the new parent account is created with — never reuses the
            # student's MPIN; (2) when the parent already exists, this proves
            # the student is authorized to link to that parent (otherwise any
            # student could claim any parent as theirs).
            if not payload.parent_mpin:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="A parent MPIN is required to register a student account.",
                )

            from app.core.usernames import find_by_username
            parents = await find_by_username(db, school.id, payload.parent_username, UserRole.parent)
            if len(parents) > 1:
                # Two parents differ only in capital letters; the family must
                # type theirs exactly. Same wording as a mismatch, so it says
                # nothing more about which accounts exist.
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Parent username or MPIN is incorrect.",
                )
            parent = parents[0] if parents else None
            if parent:
                # Existing parent — verify the supplied parent MPIN matches.
                # Generic error so we don't leak whether the parent exists.
                parent_wrong = HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Parent username or MPIN is incorrect.",
                )
                if not await mpin_matches(
                    parent, payload.parent_mpin, request,
                    locked_status=parent_wrong.status_code, locked_detail=parent_wrong.detail,
                ):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Parent username or MPIN is incorrect.",
                    )
                parent_user_id = parent.id
            else:
                # Refuse to squat on an existing non-parent username (admin,
                # teacher, or student). Username uniqueness is per-role-blind
                # in the schema but we don't want a student creating a "parent"
                # row that collides with an admin's username.
                # Look-alikes count, as for the student's own username.
                try:
                    new_parent_name = clean_username(payload.parent_username)
                except ValueError as e:
                    raise HTTPException(status_code=422, detail=f"Parent: {e}")
                if await username_taken(db, school.id, new_parent_name):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="The parent username is already in use by another account.",
                    )

                # Parent account doesn't exist — auto-create it with the
                # student-supplied parent MPIN (NOT the student's own MPIN),
                # in the same school as the student.
                new_parent = User(
                    username=new_parent_name,
                    mpin_hash=await hash_mpin_async(payload.parent_mpin),
                    role="parent",
                    school_id=school.id,
                    is_active=True,
                    is_approved=False,
                    academic_year_id=current_year.id,
                )
                db.add(new_parent)
                try:
                    await db.flush()
                except IntegrityError:
                    await db.rollback()
                    raise _registration_conflict()
                parent_user_id = new_parent.id

        grade = payload.grade if payload.grade in (8, 9, 10) else 8
        subjects = payload.additional_subjects or []

        profile = StudentProfile(
            user_id=user.id,
            grade=grade,
            parent_user_id=parent_user_id,
            additional_subjects=subjects,
            school_id=school.id,
        )
        db.add(profile)

    # The username/phone checks above are read-then-write, so two concurrent
    # registrations can both pass them and collide at the index — here or at
    # either flush above. Translate that into a conflict rather than letting a
    # raw IntegrityError surface as a 500.
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise _registration_conflict()
    await db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    response: Response,
    payload: UserLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticate user with username + 6-digit MPIN.
    Returns a JWT token on success.
    """
    ip = _get_client_ip(request)
    rate_key = f"rate_limit:login:{ip}:{payload.username}"
    if await redis_manager.rate_limit(rate_key, max_attempts=10, window_seconds=60):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please wait 60 seconds and try again.",
            headers={"Retry-After": "60"},
        )

    # Resolve which account this login targets. Usernames are unique per school,
    # so the lookup is scoped by school. The school-less platform owner is tried
    # first when no school is selected, so the owner never needs to pick one.
    user = None
    school: Optional[School] = None
    year_closed = False
    if payload.school_id is None:
        owner_result = await db.execute(
            select(User).where(
                User.username == payload.username,
                User.role == UserRole.owner,
                User.school_id.is_(None),
                User.deleted_at.is_(None),
            )
        )
        user = owner_result.scalar_one_or_none()

    if user is None:
        school = await _resolve_school(db, payload.school_id)
        result = await db.execute(
            select(User).where(
                User.username == payload.username,
                User.school_id == school.id,
                User.deleted_at.is_(None),
            )
        )
        user = result.scalar_one_or_none()
        if user is None:
            # Checked like a live account below (lockout, MPIN), and only then
            # told to sign up again.
            user = await _account_closed_with_year(db, school.id, payload.username)
            year_closed = user is not None

    # Check per-user lockout before touching the DB password check
    if user and await redis_manager.is_user_locked_out(user.id, ip):
        logger.warning(
            "Login blocked: account locked out user_id=%s username=%r ip=%s",
            user.id, payload.username, ip,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to too many failed attempts. Try again in 15 minutes.",
            headers={"Retry-After": "900"},
        )

    # Constant-time in the sense that matters here: the same bcrypt work is
    # done whether or not the username exists. The previous short-circuit
    # skipped hashing entirely for an unknown user, leaving a ~60x latency
    # gap that answered "does this account exist?" despite identical bodies.
    if not await verify_mpin_constant_time_async(payload.mpin, user):
        # Record the failure against the user (if the username exists)
        if user:
            locked = await redis_manager.record_failed_login(user.id, ip)
            logger.warning(
                "Failed login user_id=%s username=%r ip=%s%s",
                user.id, payload.username, ip,
                " — account now locked" if locked else "",
            )
        else:
            logger.warning(
                "Failed login for unknown username=%r ip=%s", payload.username, ip,
            )

        # Watch for the shape the limiters miss. The per-(IP, username) cap
        # stops someone grinding one account; it does nothing about one password
        # tried once against many, which is what walking a class list looks
        # like. Counts distinct usernames per IP and escalates to ERROR — and so
        # to a Sentry event — once it stops looking like ordinary mistyping.
        # Runs for unknown usernames too, since that is most of a spray.
        await note_failed_login(payload.username, ip)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or MPIN.",
        )

    # Account-state gate (approved / active / not-deleted). Decision is a pure,
    # tested function in app.core.account_state; the logging and the raise stay
    # here where the caller's IP is in scope.
    block = "year_closed" if year_closed else login_block_reason(user)
    if block:
        logger.warning(
            "Login rejected: %s account user_id=%s ip=%s", block, user.id, ip,
        )
        raise login_block_response(block)

    # ── Second factor ────────────────────────────────────────────────────────
    # Checked *after* the MPIN, deliberately. Answering "MFA required" before
    # verifying the password would tell an attacker which accounts are
    # privileged and enrolled, for free — the same enumeration mistake the
    # constant-time MPIN check exists to avoid. By this point the caller has
    # already proved they know the MPIN, so revealing it costs nothing.
    #
    # A wrong code counts towards the lockout exactly as a wrong MPIN does. The
    # login rate limit is per IP, so without this, guesses spread across many
    # addresses had no limit on a six-digit code.
    if user.mfa_enabled:
        if payload.recovery_code:
            # Re-read the codes under a row lock: five logins sending the same
            # code at once each found it unspent and each got a session.
            await db.refresh(user, attribute_names=["mfa_recovery_codes"], with_for_update=True)
            ok, remaining = consume_recovery_code(
                payload.recovery_code, user.mfa_recovery_codes
            )
            if not ok:
                await redis_manager.record_failed_login(user.id, ip)
                logger.warning(
                    "MFA recovery code rejected user_id=%s ip=%s", user.id, ip,
                )
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid recovery code.",
                )
            # Burn it. Assigning a new list rather than mutating in place so
            # SQLAlchemy sees the JSON column as dirty and actually persists it.
            user.mfa_recovery_codes = remaining
            await db.commit()
            logger.warning(
                "MFA satisfied by recovery code user_id=%s ip=%s remaining=%d",
                user.id, ip, len(remaining),
            )
        elif not payload.mfa_code:
            # 401 with a marker the client can branch on, rather than a bare
            # rejection — the app needs to know to show the code prompt.
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="mfa_required",
            )
        else:
            step = matched_step(user.mfa_secret, payload.mfa_code)
            # Each code signs in once. It stays valid for its whole drift
            # window, so a code read over a shoulder or relayed by a phishing
            # page could otherwise be used again. SET NX makes the claim
            # atomic, so two logins with one code at once cannot both pass.
            fresh = step is not None and await redis_manager.consume_idempotency_key(
                f"mfa_step:{user.id}:{step}",
                ttl_seconds=(2 * ALLOWED_DRIFT_STEPS + 1) * STEP_SECONDS,
            )
            if not fresh:
                await redis_manager.record_failed_login(user.id, ip)
                logger.warning(
                    "MFA code rejected user_id=%s ip=%s%s", user.id, ip,
                    " (already used)" if step is not None else "",
                )
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid authentication code.",
                )

    # Successful login — clear any prior failure counters for this caller
    await redis_manager.clear_failed_logins(user.id, ip)

    token_data = {"sub": str(user.id), "role": user.role, "school_id": user.school_id}
    access_token = create_access_token(data=token_data)
    refresh_token = create_refresh_token(data=token_data)

    # Set a Secure HttpOnly cookie for web browser clients.
    # Mobile clients use the Bearer token from the JSON body and ignore this.
    _set_session_cookie(response, access_token)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        role=user.role,
        user_id=user.id,
        username=user.username,
        school_id=user.school_id,
        school_name=school.name if school else None,
    )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh_access_token(
    response: Response,
    payload: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    """Exchange a valid refresh token for a new access token + rotated refresh token.
    The used refresh token's JTI is immediately blacklisted so it cannot be reused.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        data = decode_access_token(payload.refresh_token)
        if data.get("type") != "refresh":
            raise credentials_exception
        user_id_raw = data.get("sub")
        if user_id_raw is None:
            raise credentials_exception
        user_id = int(user_id_raw)
        jti = data.get("jti")
        exp = data.get("exp")
    except (PyJWTError, ValueError):
        raise credentials_exception

    # Reject already-used (blacklisted) tokens.
    if jti and await redis_manager.is_jti_revoked(jti):
        # A token consumed by rotation and replayed later means two parties
        # hold it: whoever rotated first may be an attacker with a stolen
        # token. End every session so both must sign in again. A replay within
        # the grace window is a lost response or a double refresh, so it's only
        # refused; a logged-out token's stale retry isn't marked as rotated.
        age = await redis_manager.rotated_jti_age(jti)
        if age is not None and age > REFRESH_REUSE_GRACE_SECONDS:
            reused_by = (await db.execute(
                select(User).where(User.id == user_id, User.deleted_at.is_(None))
            )).scalar_one_or_none()
            if reused_by is not None:
                revoke_all_sessions(reused_by)
                await db.commit()
                logger.warning(
                    "Refresh token replayed %.0fs after rotation for user %s; "
                    "all sessions ended.", age, user_id)
        raise credentials_exception

    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if user is None or not user.is_approved or not user.is_active:
        raise credentials_exception
    # An MPIN change or reset since this token was issued ends it — otherwise
    # rotation would keep a leaked MPIN's session alive for the full 30 days.
    if token_predates_revocation(data, user):
        raise credentials_exception
    # Refuse to mint a new session for a suspended school. Without this the
    # rotation below would hand out a fresh 30-day refresh token, letting a
    # suspended school renew access indefinitely.
    if user.school_id is not None and not await is_school_active_cached(
        user.school_id, db
    ):
        raise credentials_exception

    # Blacklist the consumed JTI (TTL = remaining lifetime of the old token)
    if jti and exp:
        remaining = max(int(exp - datetime.now(timezone.utc).timestamp()), 1)
        await redis_manager.revoke_jti(
            jti, remaining,
            rotated_at=datetime.now(timezone.utc).timestamp())

    token_data = {"sub": str(user.id), "role": user.role, "school_id": user.school_id}
    new_access_token = create_access_token(data=token_data)
    new_refresh_token = create_refresh_token(data=token_data)
    _set_session_cookie(response, new_access_token)
    return RefreshResponse(access_token=new_access_token, refresh_token=new_refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    body: Optional[dict] = Body(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Invalidate the session completely:
    - Access token JTI is blacklisted in Redis (checked on every request).
    - Refresh token JTI is also blacklisted when the client sends it in the
      request body as {"refresh_token": "<token>"}. This prevents a captured
      refresh token from minting new access tokens after logout.
    - FCM token is cleared so no further push notifications are sent.
    """
    # Revoke the access token.
    access_token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if access_token:
        try:
            at_payload = decode_access_token(access_token)
            jti = at_payload.get("jti")
            exp = at_payload.get("exp")
            if jti and exp:
                remaining = max(int(exp - datetime.now(timezone.utc).timestamp()), 1)
                await redis_manager.revoke_access_jti(jti, remaining)
        except Exception:
            pass  # already invalid/expired — nothing to do

    # Revoke the refresh token if the client provided it.
    if isinstance(body, dict):
        refresh_token = body.get("refresh_token")
        if refresh_token and isinstance(refresh_token, str):
            try:
                rt_payload = decode_access_token(refresh_token)
                if rt_payload.get("type") == "refresh":
                    rt_jti = rt_payload.get("jti")
                    rt_exp = rt_payload.get("exp")
                    if rt_jti and rt_exp:
                        remaining = max(int(rt_exp - datetime.now(timezone.utc).timestamp()), 1)
                        await redis_manager.revoke_jti(rt_jti, remaining)
            except Exception:
                pass  # invalid/expired refresh token — nothing to do

    current_user.fcm_token = None
    await db.commit()

    _clear_session_cookie(response)



@router.put("/fcm-token", status_code=status.HTTP_204_NO_CONTENT)
async def update_fcm_token(
    payload: FcmTokenUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Store or update the FCM device token for the authenticated user.

    A device token belongs to one account at a time. When a session ends
    without a logout (expiry, or a reinstall that clears the sign-in) the old
    account kept the token, so on a shared phone or school tablet the next
    person received the previous user's notifications too.
    """
    token = payload.fcm_token.strip()
    await db.execute(
        sa_update(User)
        .where(User.fcm_token == token, User.id != current_user.id)
        .values(fcm_token=None)
    )
    current_user.fcm_token = token
    await db.commit()


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    from urllib.parse import urlparse
    pic = current_user.profile_pic_url

    if pic:
        if not pic.startswith("http"):
            # Legacy format: "bucket/key" path stored directly
            parts = pic.split("/", 1)
            if len(parts) == 2:
                try:
                    pic = storage_service.get_public_url(parts[0], parts[1])
                except Exception:
                    pic = None
        else:
            # Check for internal MinIO hostname (minio:9000, minio.railway.internal, etc.)
            parsed = urlparse(pic)
            is_internal = (
                "minio" in parsed.hostname
                and not parsed.hostname.startswith("api.")
            ) if parsed.hostname else False
            if is_internal:
                # Extract bucket and key from the URL path and rebuild as proxy URL
                try:
                    path = parsed.path.lstrip("/")  # e.g. "mindforge-profiles/profiles/7/avatar.jpg"
                    bucket, key = path.split("/", 1)
                    pic = storage_service.get_public_url(bucket, key)
                except Exception:
                    pic = None

    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        is_active=current_user.is_active,
        is_approved=current_user.is_approved,
        created_at=current_user.created_at,
        deleted_at=current_user.deleted_at,
        profile_pic_url=pic,
    )


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_account(
    request: Request,
    response: Response,
    body: Optional[dict] = Body(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Self-service account deletion — required by Play Store / App Store.

    Deletion policy (set 2026-05-14):
      • Admins cannot self-delete — use the admin user-management endpoints.
      • Students cannot self-delete — their account is created and managed by
        a parent (and the school). Only the linked parent or an admin can
        delete a student account.
      • When a parent self-deletes, the deletion cascades to the parent's one
        linked student account (parent + child are removed together). If the
        parent has more than one linked active student, the request is
        rejected — the school must intervene to pick which child to keep.

    Soft-delete sets `deleted_at` + `is_active=False` so historical rows
    referencing the user (attendance, grades, fees, audit trail) stay intact.
    Revokes the current access + refresh tokens and clears the FCM token.
    """
    from app.models.user import UserRole

    # Role policy (admin / student / owner may not self-delete) lives in
    # app.core.account_state so it is unit-tested. Owner was previously missing
    # here and fell through to soft-delete itself.
    blocked = self_delete_block_reason(current_user.role)
    if blocked:
        logger.info(
            "Self-delete blocked: role=%s user_id=%s", blocked, current_user.id,
        )
        raise self_delete_block_response(blocked)

    # ── Parent role: find linked active student(s) and cascade ────────────────
    cascade_student: Optional[User] = None
    if current_user.role == UserRole.parent:
        linked_result = await db.execute(
            select(User)
            .join(StudentProfile, StudentProfile.user_id == User.id)
            .where(
                StudentProfile.parent_user_id == current_user.id,
                User.deleted_at.is_(None),
            )
        )
        linked_students = linked_result.scalars().all()
        if len(linked_students) > 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "This parent account is linked to more than one student. "
                    "Self-deletion would remove multiple accounts at once. "
                    "Please contact the school admin to delete one specific "
                    "student before deleting the parent account."
                ),
            )
        if len(linked_students) == 1:
            cascade_student = linked_students[0]

    # Revoke the access token JTI so the same bearer can't be reused.
    access_token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if access_token:
        try:
            at_payload = decode_access_token(access_token)
            jti = at_payload.get("jti")
            exp = at_payload.get("exp")
            if jti and exp:
                remaining = max(int(exp - datetime.now(timezone.utc).timestamp()), 1)
                await redis_manager.revoke_access_jti(jti, remaining)
        except Exception:
            pass

    # Revoke the refresh token if the client sent it.
    if isinstance(body, dict):
        refresh_token = body.get("refresh_token")
        if refresh_token and isinstance(refresh_token, str):
            try:
                rt_payload = decode_access_token(refresh_token)
                if rt_payload.get("type") == "refresh":
                    rt_jti = rt_payload.get("jti")
                    rt_exp = rt_payload.get("exp")
                    if rt_jti and rt_exp:
                        remaining = max(
                            int(rt_exp - datetime.now(timezone.utc).timestamp()), 1
                        )
                        await redis_manager.revoke_jti(rt_jti, remaining)
            except Exception:
                pass

    current_user.fcm_token = None
    current_user.soft_delete()
    photo_urls = await _forget_personal_details(db, current_user)

    from app.models.audit_log import AuditLog

    # Audit-log the self-deletion. Admin id is the same user (acting on self).
    db.add(AuditLog(
        admin_id=current_user.id,
        action="self_delete",
        target_type="user",
        target_id=current_user.id,
        details={"username": current_user.username, "role": current_user.role.value},
        school_id=current_user.school_id,
    ))

    # Cascade soft-delete to the parent's single linked student (if any).
    # We don't know the student's session JTIs so we can't blacklist them in
    # Redis — the student's tokens will keep working until natural expiry.
    # The student row is `is_active=False + deleted_at` set, so any further
    # request that hits the User lookup (login, /auth/me, every protected
    # endpoint that filters on deleted_at IS NULL) will fail authentication.
    if cascade_student is not None:
        cascade_student.fcm_token = None
        cascade_student.soft_delete()
        photo_urls += await _forget_personal_details(db, cascade_student)
        db.add(AuditLog(
            admin_id=current_user.id,
            action="self_delete_cascade_child",
            target_type="user",
            target_id=cascade_student.id,
            details={
                "username": cascade_student.username,
                "role": cascade_student.role.value,
                "triggered_by_parent_id": current_user.id,
                "triggered_by_parent_username": current_user.username,
            },
            school_id=current_user.school_id,
        ))

    await db.commit()
    for url in photo_urls:
        try:
            await storage_service.delete_by_media_url(url)
        except Exception:
            logger.warning("Could not delete a deleted account's photo.", exc_info=True)
    _clear_session_cookie(response)


async def _forget_personal_details(db: AsyncSession, user: User) -> list[str]:
    """Clear what a deleted account holds about the person (QA 2026-12-17).

    Deleting an account only marked it deleted: the phone number, email and
    profile photo (link and file) stayed for good. Records the school keeps —
    attendance, marks, fees, the audit trail — still point at the row, and the
    username stays so they read sensibly. Returns the photo links whose files
    to remove once the deletion is committed.
    """
    urls = [u for u in (user.profile_pic_url,) if u]
    user.profile_pic_url = None
    user.phone = None
    user.email = None
    profile = (await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user.id)
    )).scalar_one_or_none()
    if profile is not None and profile.profile_pic_url:
        if profile.profile_pic_url not in urls:
            urls.append(profile.profile_pic_url)
        profile.profile_pic_url = None
    return urls


# ═══════════════════════════════════════════════════════════════════════════════
# MFA (admin and owner only)
# ═══════════════════════════════════════════════════════════════════════════════
#
# Scoped to privileged roles on purpose. A compromised student MPIN costs one
# student's records; a compromised admin costs a school's, and the owner's costs
# every school on the platform. TOTP for parents and students — many sharing a
# family device, most without an authenticator app — would produce far more
# lockouts than compromises prevented.
#
# Enrolment is two steps so an abandoned attempt cannot lock anyone out: /setup
# issues a secret but leaves MFA off, and only /confirm — which requires a
# working code — flips mfa_enabled.

_MFA_ROLES = (UserRole.admin, UserRole.owner)


def _require_mfa_eligible(user: User) -> None:
    if user.role not in _MFA_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Two-factor authentication is available for admin and owner accounts.",
        )


@router.get("/mfa/status")
async def mfa_status(current_user: User = Depends(get_current_user)):
    """Whether MFA is on, and whether this account may use it."""
    return {
        "eligible": current_user.role in _MFA_ROLES,
        "enabled": bool(current_user.mfa_enabled),
        "recovery_codes_remaining": len(current_user.mfa_recovery_codes or []),
    }


@router.post("/mfa/setup")
async def mfa_setup(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Issue a TOTP secret and the QR payload. Does **not** enable MFA.

    Re-runnable while disabled: each call replaces the pending secret, so a user
    who abandoned a half-finished enrolment just starts again.
    """
    _require_mfa_eligible(current_user)
    if current_user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Two-factor authentication is already enabled.",
        )

    secret = generate_secret()
    current_user.mfa_secret = secret
    await db.commit()

    _security_audit.warning(
        "MFA setup started user_id=%s role=%s", current_user.id, current_user.role,
    )
    return {
        "secret": secret,
        "provisioning_uri": provisioning_uri(current_user.username, secret),
    }


@router.post("/mfa/confirm")
async def mfa_confirm(
    payload: MfaCodeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Verify a code from the authenticator, then enable MFA.

    Returns the recovery codes once and never again — only their hashes are
    stored. The client is responsible for making the user save them before
    leaving the screen.
    """
    _require_mfa_eligible(current_user)
    if current_user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Two-factor authentication is already enabled.",
        )
    if not current_user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start setup before confirming.",
        )
    if not verify_totp(current_user.mfa_secret, payload.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That code didn't match. Check your authenticator and try again.",
        )

    plain, hashed = generate_recovery_codes()
    current_user.mfa_recovery_codes = hashed
    current_user.mfa_enabled = True
    await db.commit()

    _security_audit.warning(
        "MFA enabled user_id=%s role=%s", current_user.id, current_user.role,
    )
    return {"enabled": True, "recovery_codes": plain}


@router.post("/mfa/disable")
async def mfa_disable(
    payload: MfaDisableRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Turn MFA off. Requires the MPIN *and* a current code or recovery code.

    Re-authenticating matters here: without it, anyone who walks up to an
    unlocked, already-signed-in session could strip the second factor off the
    account — which would make MFA protect only the login screen.
    """
    _require_mfa_eligible(current_user)
    if not current_user.mfa_enabled:
        return {"enabled": False}

    # 400, not 401: the app reads 401 as an expired session, refreshes it and
    # sends the request again, so one typo counted as several wrong tries and
    # locked the account (QA 2026-12-20).
    if not await mpin_matches(current_user, payload.mpin, request):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="That MPIN is incorrect.",
        )

    # Same rules as the code at sign-in (QA 2026-12-12): here a wrong code
    # wasn't counted, so someone holding an unlocked session and the MPIN could
    # guess all million codes, and a code already used to sign in worked again.
    satisfied = False
    if payload.code:
        step = matched_step(current_user.mfa_secret, payload.code)
        satisfied = step is not None and await redis_manager.consume_idempotency_key(
            f"mfa_step:{current_user.id}:{step}",
            ttl_seconds=(2 * ALLOWED_DRIFT_STEPS + 1) * STEP_SECONDS,
        )
    if not satisfied and payload.recovery_code:
        await db.refresh(current_user, attribute_names=["mfa_recovery_codes"],
                         with_for_update=True)
        satisfied, remaining = consume_recovery_code(
            payload.recovery_code, current_user.mfa_recovery_codes
        )
        if satisfied:
            current_user.mfa_recovery_codes = remaining
    if not satisfied:
        # Counts towards the lockout, which mpin_matches enforces above.
        await redis_manager.record_failed_login(current_user.id, client_ip(request))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That code wasn't accepted. Enter the current code from your "
                   "authenticator app, or an unused recovery code.",
        )

    current_user.mfa_enabled = False
    current_user.mfa_secret = None
    current_user.mfa_recovery_codes = None
    await db.commit()

    _security_audit.warning(
        "MFA disabled user_id=%s role=%s", current_user.id, current_user.role,
    )
    return {"enabled": False}
