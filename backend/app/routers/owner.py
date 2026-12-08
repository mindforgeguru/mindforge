"""
Owner (platform super-admin) router.

Only ``UserRole.owner`` accounts reach these endpoints. The owner sits above all
tenants: they create/suspend schools and provision each school's admin(s). They
never touch student/teacher data — that's the school admins' job.
"""

import re
import unicodedata
from typing import List

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.username_guard import username_taken
from app.core.username_identity import confusable_skeleton
from app.core.database import get_db
from app.core.security import get_current_owner, hash_mpin_async
from app.models.audit_log import AuditLog
from app.models.feedback import FeedbackReport
from app.models.school import School
from app.models.user import User, UserRole
from app.schemas.school import (
    SchoolAdminCreate,
    SchoolCreate,
    SchoolOwnerResponse,
    SchoolUpdate,
)
from app.schemas.feedback import OwnerFeedbackResponse
from app.schemas.user import UserResponse

router = APIRouter()


def _slugify(name: str) -> str:
    """Derive a URL-safe slug from a school name."""
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    # The column holds 80 characters; leave room for a "-12" suffix.
    return s[:70].strip("-") or "school"


def _name_key(name: str) -> str:
    """A school name for comparison: case, look-alike letters, punctuation and
    spacing don't count ("QA-School" is "qa  school")."""
    return " ".join("".join(
        ch if unicodedata.category(ch)[0] in "LNM" else " "
        for ch in confusable_skeleton(name)
    ).split())


def _refuse_duplicate_name(name: str, existing: List[str]) -> None:
    key = _name_key(name)
    twin = next((n for n in existing
                 if n == name or (key and _name_key(n) == key)), None)
    if twin is None:
        return
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(f"A school named '{name}' already exists. Choose a different name."
                if twin == name else
                f"'{name}' is too close to the existing school '{twin}'. "
                f"Choose a different name."),
    )


def _unique_slug(base: str, taken: set) -> str:
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


async def _counts_for(db: AsyncSession, school_id: int) -> dict:
    """Per-role active user counts for a school."""
    rows = (await db.execute(
        select(User.role, func.count(User.id))
        .where(User.school_id == school_id, User.deleted_at.is_(None))
        .group_by(User.role)
    )).all()
    by_role = {role: n for role, n in rows}
    return {
        "admin_count": by_role.get(UserRole.admin, 0),
        "teacher_count": by_role.get(UserRole.teacher, 0),
        "student_count": by_role.get(UserRole.student, 0),
        "parent_count": by_role.get(UserRole.parent, 0),
    }


def _to_response(school: School, counts: dict) -> SchoolOwnerResponse:
    return SchoolOwnerResponse(
        id=school.id,
        name=school.name,
        slug=school.slug,
        logo_url=school.logo_url,
        address=school.address,
        contact_email=school.contact_email,
        contact_phone=school.contact_phone,
        is_active=school.is_active,
        subscription_status=school.subscription_status,
        subscription_plan=school.subscription_plan,
        created_at=school.created_at,
        **counts,
    )


@router.get("/schools", response_model=List[SchoolOwnerResponse])
async def list_schools(
    db: AsyncSession = Depends(get_db),
    current_owner: User = Depends(get_current_owner),
):
    """Every school on the platform, with per-role user counts, newest first."""
    schools = (await db.execute(
        select(School).order_by(School.created_at.desc())
    )).scalars().all()
    out: List[SchoolOwnerResponse] = []
    for s in schools:
        out.append(_to_response(s, await _counts_for(db, s.id)))
    return out


@router.post("/schools", response_model=SchoolOwnerResponse,
             status_code=status.HTTP_201_CREATED)
async def create_school(
    payload: SchoolCreate,
    db: AsyncSession = Depends(get_db),
    current_owner: User = Depends(get_current_owner),
):
    """Onboard a new school. Slug is derived from the name when not supplied and
    must be unique across the platform."""
    rows = (await db.execute(select(School.name, School.slug))).all()
    # Names must differ whether or not a slug is given: with a slug, a second
    # "QA Years 1201" used to be accepted and the login picker showed two.
    _refuse_duplicate_name(payload.name, [n for n, _ in rows])
    if payload.slug:
        slug = payload.slug
        if any(s == slug for _, s in rows):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A school with slug '{slug}' already exists. Choose a different slug.",
            )
    else:
        # The owner console only asks for a name, so names must differ; the
        # slug is then made unique. Slugs alone can't tell names apart: they
        # drop non-Latin letters, so every Hindi or Gujarati name was "school"
        # and the second one was refused as a duplicate.
        slug = _unique_slug(_slugify(payload.name), {s for _, s in rows})

    school = School(
        name=payload.name,
        slug=slug,
        logo_url=payload.logo_url,
        address=payload.address,
        contact_email=payload.contact_email,
        contact_phone=payload.contact_phone,
        subscription_plan=payload.subscription_plan,
        is_active=True,
        subscription_status="active",
    )
    db.add(school)
    try:
        await db.commit()
    except IntegrityError:
        # Created by a request at the same moment (the slug is unique).
        await db.rollback()
        raise HTTPException(status_code=409, detail="That school was just created.")
    await db.refresh(school)
    return _to_response(school, await _counts_for(db, school.id))


async def _get_school_or_404(db: AsyncSession, school_id: int) -> School:
    school = (await db.execute(
        select(School).where(School.id == school_id)
    )).scalar_one_or_none()
    if school is None:
        raise HTTPException(status_code=404, detail="School not found.")
    return school


@router.patch("/schools/{school_id}", response_model=SchoolOwnerResponse)
async def update_school(
    school_id: int,
    payload: SchoolUpdate,
    db: AsyncSession = Depends(get_db),
    current_owner: User = Depends(get_current_owner),
):
    """Edit a school's details, suspend/reactivate it, or change its plan.
    A suspended school (is_active=False) drops out of the public picker and its
    users can no longer log in — no data is deleted."""
    school = await _get_school_or_404(db, school_id)
    data = payload.model_dump(exclude_none=True)
    if "name" in data and data["name"] != school.name:
        _refuse_duplicate_name(data["name"], list((await db.execute(
            select(School.name).where(School.id != school_id))).scalars()))
    changes = {k: {"before": getattr(school, k), "after": v}
               for k, v in data.items() if getattr(school, k) != v}
    for field, value in data.items():
        setattr(school, field, value)
    if changes:
        # Filed under the school, so its admin sees who suspended it and when.
        db.add(AuditLog(admin_id=current_owner.id, action="owner_update_school",
                        target_type="school", target_id=school.id,
                        details=changes, school_id=school.id))
    await db.commit()
    await db.refresh(school)
    # Drop the cached is_active flag so a suspension (or reactivation) takes
    # effect on the next request rather than after the cache TTL.
    if "is_active" in data:
        from app.core.cache import invalidate_school_active
        await invalidate_school_active(school.id)
    return _to_response(school, await _counts_for(db, school.id))


@router.post("/schools/{school_id}/admins", response_model=UserResponse,
             status_code=status.HTTP_201_CREATED)
async def create_school_admin(
    school_id: int,
    payload: SchoolAdminCreate,
    db: AsyncSession = Depends(get_db),
    current_owner: User = Depends(get_current_owner),
):
    """Provision an admin for a school. The admin is created already approved so
    they can log in immediately and start onboarding their staff/students.
    Usernames are unique per school."""
    school = await _get_school_or_404(db, school_id)

    if await username_taken(db, school.id, payload.username):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this username already exists in this school.",
        )

    admin = User(
        username=payload.username,
        mpin_hash=await hash_mpin_async(payload.mpin),
        role=UserRole.admin,
        school_id=school.id,
        is_active=True,
        is_approved=True,
    )
    db.add(admin)
    db.add(AuditLog(admin_id=current_owner.id, action="owner_create_admin",
                    target_type="user", target_id=None,
                    details={"username": payload.username}, school_id=school.id))
    try:
        await db.commit()
    except IntegrityError:
        # Added by a request at the same moment (usernames are unique per school).
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="A user with this username already exists in this school.",
        )
    await db.refresh(admin)
    return admin


# ─── Problem reports from every school ───────────────────────────────────────
#
# "Report a problem" used to reach only the reporter's school admin, who can't
# fix a bug in the app. The owner sees them all, with the school named.

@router.get("/feedback", response_model=List[OwnerFeedbackResponse])
async def owner_list_feedback(
    only_open: bool = Query(False, description="Hide resolved reports"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_owner: User = Depends(get_current_owner),
):
    """Every school's problem reports: open ones first, then newest first.

    Resolved ones are included by default: the flag is shared with the school
    admin, so an admin closing a report shouldn't hide it from the owner.
    """
    stmt = (
        select(FeedbackReport, School.name)
        .outerjoin(School, School.id == FeedbackReport.school_id)
        .order_by(FeedbackReport.resolved, FeedbackReport.created_at.desc(), FeedbackReport.id.desc())
    )
    if only_open:
        stmt = stmt.where(FeedbackReport.resolved == False)  # noqa: E712
    rows = (await db.execute(stmt.offset(skip).limit(limit))).all()
    out = []
    for report, school_name in rows:
        item = OwnerFeedbackResponse.model_validate(report)
        item.school_name = school_name
        out.append(item)
    return out


@router.patch("/feedback/{report_id}/resolve", status_code=status.HTTP_204_NO_CONTENT)
async def owner_resolve_feedback(
    report_id: int,
    db: AsyncSession = Depends(get_db),
    current_owner: User = Depends(get_current_owner),
):
    """Mark any school's report resolved (shared with that school's admin)."""
    report = (await db.execute(
        select(FeedbackReport).where(FeedbackReport.id == report_id)
    )).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not report.resolved:
        report.resolved = True
        report.resolved_at = datetime.now(timezone.utc)
        await db.commit()
