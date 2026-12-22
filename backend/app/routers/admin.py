"""
Admin router — all endpoints require admin role.
"""

import logging
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from pydantic import BaseModel, Field

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from sqlalchemy import func as sqlfunc

from app.core.cpu_pool import run_cpu
from app.core.board import BoardError, clean_board
from app.services.school_branding import school_branding
from app.core.downloads import attachment
from app.core.year_label import make_year_label, next_year_label, school_year_start
from app.core.grades_offered import GradesOfferedError, checked_grades_offered
from app.core.username_guard import approved_lookalike, username_taken
from app.core.username_identity import clean_username
from app.core.holiday_attendance import holidays_among, not_on_holiday, sync_lifted
from app.core.grade_guard import require_grade_offered
from app.core.school_subjects import (
    SchoolSubjectsError, checked_school_subjects, checked_teachable, school_subjects, stored_subjects,
)
from app.core.report_math import LOW_ATTENDANCE_PERCENT, attendance_rows, marks_rows
from app.core.database import get_db
from app.core.redis_client import redis_manager
from app.services.realtime_service import publish_to_grade, publish_to_school, publish_to_users
from app.core.security import get_current_admin
from app.core.upload_utils import reject_if_oversize, validate_and_strip_exif
from app.core.school_time import parse_iso_date, school_day_start, school_today
from app.core.mpin_guard import mpin_matches
from app.core.money import inr
from app.core.fee_math import total_fee_for, balance_due, fees_to_carry, overpaid_under, refund_due, would_overpay
from app.models.academic_year import AcademicYear
from app.models.attendance import Attendance
from app.models.grade import Grade
from app.models.audit_log import AuditLog
from app.core.account_state import parent_follows_child_back
from app.models.fees import FeePayment, FeeStructure, PaymentInfo
from app.models.school import School
from app.models.test import Test
from app.models.timetable import TimetableConfig, TimetableSlot
from app.models.user import User, UserRole, StudentProfile, TeacherProfile
from app.schemas.fees import (
    FeePaymentCreate, FeePaymentResponse, FeePaymentUpdate,
    FeeStructureCreate, FeeStructureResponse, FeeStructureUpdate,
    PaymentInfoCreate, PaymentInfoResponse,
)
from app.schemas.feedback import FeedbackResponse
from app.schemas.timetable import TimetableConfigCreate, TimetableConfigResponse
from app.schemas.user import (
    AdminMpinUpdate, AdminUserEdit, BioUpdate, UserResponse, UserUpdate, UsernameUpdate,
    UserWithProfileResponse,
)
from app.services import storage_service
from app.services import pdf_service
from fastapi.responses import Response
from app.services.broadcast_service import BROADCAST_PAGE_SIZE


# A year this new can't be closed: guards a double-tapped "start new year".
NEW_YEAR_MIN_AGE_SECONDS = 60

router = APIRouter()
logger = logging.getLogger(__name__)


# ─── Audit log helper ─────────────────────────────────────────────────────────

async def _audit(
    db: AsyncSession,
    admin_id: int,
    action: str,
    target_type: str,
    target_id: Optional[int] = None,
    details: Optional[dict] = None,
) -> None:
    """Append an immutable audit-log row. Failures are swallowed so they never
    break the primary operation — the important data is in the main tables."""
    try:
        # Scope the entry to the acting admin's school so the audit log is
        # tenant-isolated. Looked up here so no call site has to thread it.
        school_id = (await db.execute(
            select(User.school_id).where(User.id == admin_id)
        )).scalar_one_or_none()
        db.add(AuditLog(
            admin_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            school_id=school_id,
        ))
        # The caller's db.commit() will flush this row together with the main change.
    except Exception:
        pass  # never let audit writes block the main operation


# ─── Admin Profile ────────────────────────────────────────────────────────────

@router.get("/profile", response_model=UserResponse)
async def get_admin_profile(
    current_admin: User = Depends(get_current_admin),
):
    """Return the current admin's profile."""
    return current_admin


@router.post("/profile/photo", status_code=status.HTTP_200_OK)
async def upload_admin_photo(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Upload or replace the admin's profile picture."""
    reject_if_oversize(file)
    raw = await file.read()
    file_bytes, ext = await run_cpu(validate_and_strip_exif, raw, file.filename or "upload")
    bucket = "mindforge-profiles"
    key = storage_service.profile_object_key(f"profiles/admin/{current_admin.id}", ext)
    await storage_service.upload_file(bucket, key, file_bytes)
    public_url = storage_service.get_public_url(bucket, key)

    result = await db.execute(select(User).where(User.id == current_admin.id))
    admin_user = result.scalar_one()
    old_url = admin_user.profile_pic_url
    admin_user.profile_pic_url = public_url
    await db.commit()
    await storage_service.delete_by_media_url(old_url)
    return {"profile_pic_url": public_url}


class SchoolBoardUpdate(BaseModel):
    board: str = Field(..., max_length=200)


@router.put("/school/board")
async def update_school_board(
    payload: SchoolBoardUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Set the exam board the AI writes this school's tests and slides for:
    ICSE, CBSE, or a board name the admin types (e.g. a state board)."""
    try:
        board = clean_board(payload.board)
    except BoardError as e:
        raise HTTPException(status_code=422, detail=str(e))
    school = (await db.execute(
        select(School).where(School.id == current_admin.school_id).with_for_update()
    )).scalar_one()
    before = school.board
    school.board = board
    await _audit(db, current_admin.id, "update_school_board", "school", school.id,
                 {"before": before, "after": board})
    await db.commit()
    return {"board": board}


class SchoolGradesUpdate(BaseModel):
    grades: List[int]


@router.put("/school/grades")
async def update_school_grades(
    payload: SchoolGradesUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Set which grades this school teaches (#5). A grade that still has
    students can't be dropped. A dropped grade's timetable from today on is
    removed; its past periods, homework, tests and fees stay as history."""
    # Lock the school first: sign-up locks it too, so a student can't register
    # into a grade between the count below and the change.
    school = (await db.execute(
        select(School).where(School.id == current_admin.school_id).with_for_update()
    )).scalar_one()
    counts = dict((await db.execute(
        select(StudentProfile.grade, sqlfunc.count(User.id))
        .join(User, User.id == StudentProfile.user_id)
        .where(User.school_id == current_admin.school_id,
               User.role == UserRole.student,
               User.deleted_at.is_(None))
        .group_by(StudentProfile.grade)
    )).all())
    try:
        grades = checked_grades_offered(payload.grades, counts)
    except GradesOfferedError as e:
        raise HTTPException(status_code=422, detail=str(e))
    before = list(school.grades_offered or [])
    school.grades_offered = grades
    dropped = sorted(set(before) - set(grades))
    cut_rows = 0
    if dropped:
        # QA 2026-12-12: a dropped grade's future periods stayed, still blocked
        # their teachers ("already has Grade 10 in period 1"), and couldn't be
        # cleared because the timetable screen no longer offers that grade.
        # Same rule as cutting periods per day: past days keep theirs.
        cut = await db.execute(
            delete(TimetableSlot).where(
                TimetableSlot.school_id == current_admin.school_id,
                TimetableSlot.grade.in_(dropped),
                TimetableSlot.slot_date >= school_today(),
            )
        )
        cut_rows = cut.rowcount or 0
    await _audit(db, current_admin.id, "update_school_grades", "school", school.id,
                 {"before": before, "after": grades, "future_slots_removed": cut_rows})
    await db.commit()
    if cut_rows:
        for g in dropped:
            await publish_to_grade(
                db, school_id=current_admin.school_id, grade=g, include_staff=True,
                payload={"event": "timetable_updated", "grade": g, "deleted": True})
    return {"grades_offered": grades}


class SchoolSubject(BaseModel):
    name: str = Field(..., max_length=200)
    grades: List[int] = Field(..., max_length=10)


class SchoolSubjectsUpdate(BaseModel):
    subjects: List[SchoolSubject] = Field(..., max_length=100)
    # The list the admin's screen was showing. Sent so that two admins
    # editing at once can't quietly undo each other.
    expected: Optional[List[SchoolSubject]] = Field(None, max_length=100)


@router.put("/school/subjects")
async def update_school_subjects(
    payload: SchoolSubjectsUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Set the subjects this school teaches and in which grades. Each subject
    is on the list once. Removing one keeps past homework, tests and marks."""
    school = (await db.execute(
        select(School).where(School.id == current_admin.school_id).with_for_update()
    )).scalar_one()
    before = school_subjects(school.subjects)
    if payload.expected is not None and (
            [(s.name, sorted(s.grades)) for s in payload.expected]
            != [(s["name"], sorted(s["grades"])) for s in before]):
        raise HTTPException(status_code=409, detail=(
            "The subject list was changed on another device. "
            "It has been refreshed; please try again."))
    try:
        subjects = checked_school_subjects(
            [s.model_dump() for s in payload.subjects], school.grades_offered)
    except SchoolSubjectsError as e:
        raise HTTPException(status_code=422, detail=str(e))
    school.subjects = subjects
    await _audit(db, current_admin.id, "update_school_subjects", "school", school.id,
                 {"before": before, "after": subjects})
    await db.commit()
    # Open apps reload their pickers.
    await publish_to_school(db, school_id=current_admin.school_id,
                            payload={"event": "school_subjects_updated"})
    return {"subjects": subjects}


@router.post("/school/logo", status_code=status.HTTP_200_OK)
async def upload_school_logo(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Upload or replace this school's logo. Shown app-wide above the MindForge
    logo. Namespaced by school so one tenant can't overwrite another's."""
    reject_if_oversize(file)
    raw = await file.read()
    file_bytes, ext = await run_cpu(validate_and_strip_exif, raw, file.filename or "upload")
    bucket = "mindforge-profiles"
    key = storage_service.profile_object_key(
        f"school/{current_admin.school_id}/logo", ext)
    await storage_service.upload_file(bucket, key, file_bytes)
    public_url = storage_service.get_public_url(bucket, key)

    result = await db.execute(
        select(School).where(School.id == current_admin.school_id))
    school = result.scalar_one()
    old_url = school.logo_url
    school.logo_url = public_url
    await db.commit()
    await storage_service.delete_by_media_url(old_url)
    return {"logo_url": public_url}


@router.put("/profile/username", status_code=status.HTTP_200_OK)
async def change_admin_username(
    payload: UsernameUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Change the admin's own username."""
    new_username = payload.username
    if await username_taken(db, current_admin.school_id, new_username,
                            exclude_user_id=current_admin.id):
        raise HTTPException(status_code=409, detail="Username already taken.")
    result = await db.execute(select(User).where(User.id == current_admin.id))
    admin_user = result.scalar_one()
    admin_user.username = new_username
    await db.commit()
    return {"username": new_username}


@router.put("/profile/mpin", status_code=status.HTTP_200_OK)
async def change_admin_mpin(
    payload: AdminMpinUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Change the admin's MPIN after verifying the current one."""
    from app.core.security import (
        hash_mpin_async, issue_session, revoke_all_sessions,
    )
    if not await mpin_matches(current_admin, payload.current_mpin, request):
        raise HTTPException(status_code=400, detail="Current MPIN is incorrect.")
    result = await db.execute(select(User).where(User.id == current_admin.id))
    admin_user = result.scalar_one()
    admin_user.mpin_hash = await hash_mpin_async(payload.new_mpin)
    # End every session, including this one, then hand the caller a new pair —
    # changing a suspected-leaked MPIN has to kick whoever else holds a token.
    revoke_all_sessions(admin_user)
    await db.commit()
    return {"message": "MPIN updated successfully.", **issue_session(admin_user)}


# ─── User Management ──────────────────────────────────────────────────────────

@router.get("/users/pending", response_model=List[UserWithProfileResponse])
async def get_pending_users(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """List all users awaiting approval, with the grade, family and subjects
    each signed up with: the admin decides from this list."""
    result = await db.execute(
        select(User, StudentProfile)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .where(
            User.is_approved == False,
            User.school_id == current_admin.school_id,
            User.deleted_at.is_(None),
        )
        .order_by(User.created_at.asc())
    )
    return await _with_profiles(db, result.all())


@router.get("/users", response_model=List[UserWithProfileResponse])
async def get_all_users(
    # Typed, so a value that is not a role is refused here (422) and never
    # reaches the database, which rejects it as an invalid enum (a 500).
    role: Optional[UserRole] = Query(None),
    grade: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """List all active, approved users. Optionally filter by role and grade."""
    base_query = (
        select(User, StudentProfile)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .where(
            User.deleted_at.is_(None),
            User.is_approved == True,
            User.school_id == current_admin.school_id,
        )
    )
    if role:
        base_query = base_query.where(User.role == role)

    # Grade filter: for students → direct grade match;
    # for parents → find parents whose linked child is in that grade.
    if grade is not None:
        if role == "parent":
            child_ids_q = (
                select(StudentProfile.parent_user_id)
                .join(User, User.id == StudentProfile.user_id)
                .where(StudentProfile.grade == grade, User.deleted_at.is_(None))
            )
            base_query = base_query.where(User.id.in_(child_ids_q))
        else:
            base_query = base_query.where(StudentProfile.grade == grade)

    result = await db.execute(base_query.order_by(User.created_at.desc()))
    return await _with_profiles(db, result.all())


async def _with_profiles(db: AsyncSession, rows) -> List[UserWithProfileResponse]:
    """(User, StudentProfile or None) rows as the admin's user lists show them."""
    # Batch-fetch parent usernames
    parent_ids = {
        profile.parent_user_id
        for user, profile in rows
        if profile and profile.parent_user_id
    }
    parent_username_map: dict[int, str] = {}
    if parent_ids:
        pu_result = await db.execute(select(User).where(User.id.in_(parent_ids)))
        for pu in pu_result.scalars().all():
            parent_username_map[pu.id] = pu.username

    # Batch-fetch linked student usernames for parent rows
    parent_user_ids_in_result = {user.id for user, _ in rows if user.role == UserRole.parent}
    # A parent may have several children (siblings); the map used to keep only
    # the last one, so the admin saw one child and editing it acted on all.
    children_map: dict[int, list[str]] = {}
    if parent_user_ids_in_result:
        linked_students_result = await db.execute(
            select(User, StudentProfile)
            .join(StudentProfile, StudentProfile.user_id == User.id)
            .where(StudentProfile.parent_user_id.in_(parent_user_ids_in_result), User.deleted_at.is_(None))
            .order_by(User.username)
        )
        for su, sp in linked_students_result.all():
            children_map.setdefault(sp.parent_user_id, []).append(su.username)

    # Batch-fetch teacher profiles for subjects
    teacher_ids = {user.id for user, _ in rows if user.role == UserRole.teacher}
    teacher_subjects_map: dict[int, list] = {}
    if teacher_ids:
        tp_result = await db.execute(
            select(TeacherProfile).where(TeacherProfile.user_id.in_(teacher_ids))
        )
        for tp in tp_result.scalars().all():
            teacher_subjects_map[tp.user_id] = tp.teachable_subjects or []

    return [
        UserWithProfileResponse(
            id=user.id,
            username=user.username,
            role=user.role,
            is_active=user.is_active,
            is_approved=user.is_approved,
            created_at=user.created_at,
            deleted_at=user.deleted_at,
            phone=user.phone,
            email=user.email,
            grade=profile.grade if profile else None,
            parent_user_id=profile.parent_user_id if profile else None,
            parent_username=parent_username_map.get(profile.parent_user_id) if profile and profile.parent_user_id else None,
            student_username=(children_map.get(user.id) or [None])[0] if user.role == UserRole.parent else None,
            student_usernames=children_map.get(user.id, []) if user.role == UserRole.parent else None,
            teachable_subjects=teacher_subjects_map.get(user.id) if user.role == UserRole.teacher else None,
            additional_subjects=profile.additional_subjects if profile else None,
        )
        for user, profile in rows
    ]


@router.put("/users/{user_id}", response_model=UserWithProfileResponse)
async def edit_user(
    user_id: int,
    payload: AdminUserEdit,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Edit a user's username, role, grade (students), or reset their MPIN."""
    relinked_children: List[int] = []  # students linked/unlinked via a parent
    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.school_id == current_admin.school_id,
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.role == UserRole.admin:
        raise HTTPException(status_code=403, detail="Cannot modify admin account.")
    if payload.grade is not None:
        offered = (await db.execute(
            select(School.grades_offered).where(School.id == current_admin.school_id)
        )).scalar_one()
        if payload.grade not in offered:
            raise HTTPException(
                status_code=422,
                detail=f"This school doesn't have a Grade {payload.grade}.",
            )

    # Update phone
    if payload.phone is not None:
        # Not unique: siblings share a family phone (migration 043).
        user.phone = payload.phone.strip() or None

    # Update email
    if payload.email is not None:
        user.email = payload.email.strip() or None

    # Update username
    if payload.username and payload.username != user.username:
        if await username_taken(db, current_admin.school_id, payload.username,
                                exclude_user_id=user_id):
            raise HTTPException(status_code=409, detail="Username already taken.")
        user.username = payload.username

    # Reset MPIN
    if payload.new_mpin:
        from app.core.security import hash_mpin_async, revoke_all_sessions
        user.mpin_hash = await hash_mpin_async(payload.new_mpin)
        # A reset is how a leaked MPIN is recovered; the sessions it opened go too.
        revoke_all_sessions(user)

    # Handle role change — migrate profiles as needed
    old_role = user.role
    new_role = payload.role if payload.role and payload.role != old_role else None

    # A school admin manages student / teacher / parent accounts only. Neither
    # `admin` nor `owner` may be granted here: `owner` is the platform-wide
    # super-admin (cross-school), so allowing it would let an admin mint a
    # tenant-boundary-crossing account — a privilege escalation. Both
    # privileged roles are seeded / provisioned out of band, never via this
    # self-service edit.
    if new_role and new_role in (UserRole.admin, UserRole.owner):
        raise HTTPException(
            status_code=403,
            detail=f"Cannot change a user's role to {new_role.value}.",
        )

    if new_role:
        from app.core.role_change import role_change_block
        old_role_name = old_role.value if hasattr(old_role, "value") else str(old_role)
        reason = await role_change_block(db, user, old_role_name)
        if reason:
            raise HTTPException(status_code=409, detail=reason)
        # Remove old profile
        if old_role == UserRole.student:
            old_profile = await db.execute(
                select(StudentProfile).where(StudentProfile.user_id == user_id)
            )
            sp = old_profile.scalar_one_or_none()
            if sp:
                await db.delete(sp)
        elif old_role == UserRole.teacher:
            old_tp = await db.execute(
                select(TeacherProfile).where(TeacherProfile.user_id == user_id)
            )
            tp = old_tp.scalar_one_or_none()
            if tp:
                await db.delete(tp)

        user.role = new_role

        # Create new profile
        if new_role == UserRole.student:
            grade = payload.grade if payload.grade in (8, 9, 10) else 8
            db.add(StudentProfile(
                user_id=user_id, grade=grade, school_id=current_admin.school_id
            ))
        elif new_role == UserRole.teacher:
            # The subjects ticked in the same edit were dropped here before.
            listed = await stored_subjects(db, current_admin.school_id)
            try:
                subjects = checked_teachable(listed, payload.teachable_subjects)
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e))
            db.add(TeacherProfile(
                user_id=user_id, teachable_subjects=subjects,
                school_id=current_admin.school_id,
            ))

    else:
        # No role change — update grade and/or parent_username if student
        if user.role == UserRole.student:
            profile_result = await db.execute(
                select(StudentProfile).where(StudentProfile.user_id == user_id)
            )
            sp = profile_result.scalar_one_or_none()
            if sp:
                if payload.grade is not None:
                    sp.grade = payload.grade
                if payload.additional_subjects is not None:
                    sp.additional_subjects = payload.additional_subjects
                if payload.parent_username is not None:
                    if payload.parent_username.strip() == "":
                        sp.parent_user_id = None
                    else:
                        from app.core.usernames import find_by_username
                        parent_username_clean = payload.parent_username.strip()
                        parents = await find_by_username(
                            db, current_admin.school_id, parent_username_clean, UserRole.parent)
                        if len(parents) > 1:
                            raise HTTPException(
                                status_code=409,
                                detail=(f"More than one parent account matches '{parent_username_clean}'. "
                                        f"Type the username exactly, with the same capital letters."),
                            )
                        if parents:
                            sp.parent_user_id = parents[0].id
                        else:
                            # No parent with that username — but the admin may be
                            # backfilling a parent for a legacy student account.
                            # If a non-parent user already has that username, refuse.
                            try:
                                parent_username_clean = clean_username(parent_username_clean)
                            except ValueError as e:
                                raise HTTPException(status_code=422, detail=f"Parent: {e}")
                            if await username_taken(db, current_admin.school_id, parent_username_clean):
                                raise HTTPException(
                                    status_code=409,
                                    detail=f"The username '{parent_username_clean}' is already in use by another account.",
                                )
                            if not payload.parent_mpin:
                                raise HTTPException(
                                    status_code=422,
                                    detail=(
                                        f"No parent account exists with username "
                                        f"'{parent_username_clean}'. Provide a 6-digit "
                                        f"parent MPIN to create one."
                                    ),
                                )
                            from app.core.security import hash_mpin_async
                            new_parent = User(
                                username=parent_username_clean,
                                mpin_hash=await hash_mpin_async(payload.parent_mpin),
                                role=UserRole.parent,
                                school_id=current_admin.school_id,
                                is_active=True,
                                is_approved=True,
                                academic_year_id=user.academic_year_id,
                            )
                            db.add(new_parent)
                            await db.flush()
                            sp.parent_user_id = new_parent.id

        # No role change — update student_username link if parent
        elif user.role == UserRole.parent and payload.student_username is not None:
            from app.core.usernames import find_by_username
            if payload.student_username.strip() == "":
                # Unlink: clear parent_user_id on the student linked to this
                # parent. With siblings this cleared every child at once while
                # the screen showed only one, so it's refused: link each child
                # to the right parent from that parent's account instead.
                linked = (await db.execute(
                    select(StudentProfile, User.username)
                    .join(User, User.id == StudentProfile.user_id)
                    .where(StudentProfile.parent_user_id == user_id,
                           User.deleted_at.is_(None))
                    .order_by(User.username)
                )).all()
                if len(linked) > 1:
                    names = " and ".join(n for _, n in linked)
                    raise HTTPException(
                        status_code=409,
                        detail=(f"This parent is linked to {names}, so the students "
                                f"can't be unlinked together. To move a student, enter "
                                f"their username on the right parent's account."),
                    )
                for sp, _ in linked:
                    sp.parent_user_id = None
                    relinked_children.append(sp.user_id)
            else:
                # Find the student by username and set their parent_user_id
                matches = await find_by_username(
                    db, current_admin.school_id, payload.student_username, UserRole.student)
                if len(matches) > 1:
                    raise HTTPException(
                        status_code=409,
                        detail=(f"More than one student account matches '{payload.student_username.strip()}'. "
                                f"Type the username exactly, with the same capital letters."),
                    )
                student_user = matches[0] if matches else None
                if not student_user:
                    raise HTTPException(
                        status_code=404,
                        detail=f"No student account found with username '{payload.student_username.strip()}'.",
                    )
                student_profile_res = await db.execute(
                    select(StudentProfile).where(StudentProfile.user_id == student_user.id)
                )
                student_profile = student_profile_res.scalar_one_or_none()
                if student_profile:
                    student_profile.parent_user_id = user_id
                    relinked_children.append(student_profile.user_id)

        # No role change — update teachable_subjects if teacher
        elif user.role == UserRole.teacher and payload.teachable_subjects is not None:
            tp_result = await db.execute(
                select(TeacherProfile).where(TeacherProfile.user_id == user_id)
            )
            tp = tp_result.scalar_one_or_none()
            if tp:
                listed = await stored_subjects(db, current_admin.school_id)
                try:
                    tp.teachable_subjects = checked_teachable(
                        listed, payload.teachable_subjects, keep=tp.teachable_subjects or [])
                except ValueError as e:
                    raise HTTPException(status_code=422, detail=str(e))

    # Build a compact diff for the audit record — only include fields that changed
    _dumped = payload.model_dump(exclude_none=True)
    _changed = {k: v for k, v in _dumped.items()
                if k not in ("new_mpin", "parent_mpin")}  # never log MPINs
    if "new_mpin" in _dumped:
        _changed["new_mpin"] = "***"
    if "parent_mpin" in _dumped:
        _changed["parent_mpin"] = "***"
    await _audit(db, current_admin.id, "edit_user", "user", user_id, _changed)

    await db.commit()
    await db.refresh(user)

    # Invalidate student profile cache if the edited user is/was a student,
    # and for a child linked or unlinked from this parent's account: their
    # profile showed the old parent until the cache aged out (QA 2026-12-21).
    from app.core.cache import invalidate_student_profile
    if old_role == UserRole.student or user.role == UserRole.student:
        await invalidate_student_profile(user_id)
    for child_id in relinked_children:
        await invalidate_student_profile(child_id)

    # Fetch final student profile + parent username for response
    final_profile = None
    parent_username = None
    student_username = None
    student_usernames = None
    teachable_subjects = None

    if user.role == UserRole.student:
        pr = await db.execute(
            select(StudentProfile).where(StudentProfile.user_id == user_id)
        )
        final_profile = pr.scalar_one_or_none()
        if final_profile and final_profile.parent_user_id:
            pu = await db.execute(
                select(User).where(User.id == final_profile.parent_user_id)
            )
            parent_user = pu.scalar_one_or_none()
            if parent_user:
                parent_username = parent_user.username

    elif user.role == UserRole.parent:
        student_usernames = list((await db.execute(
            select(User.username).join(StudentProfile, StudentProfile.user_id == User.id)
            .where(StudentProfile.parent_user_id == user_id, User.deleted_at.is_(None))
            .order_by(User.username)
        )).scalars().all())
        if student_usernames:
            student_username = student_usernames[0]

    elif user.role == UserRole.teacher:
        tp_res = await db.execute(
            select(TeacherProfile).where(TeacherProfile.user_id == user_id)
        )
        tp = tp_res.scalar_one_or_none()
        if tp:
            teachable_subjects = tp.teachable_subjects or []

    # Notify the edited user so their app can refresh / prompt re-login
    await redis_manager.publish({
        "target_type": "user",
        "user_id": user.id,
        "payload": {
            "event": "profile_updated",
            "new_username": user.username,
            "message": "Your account has been updated by the admin.",
        },
    })

    return UserWithProfileResponse(
        id=user.id, username=user.username, role=user.role,
        is_active=user.is_active, is_approved=user.is_approved,
        created_at=user.created_at, deleted_at=user.deleted_at,
        phone=user.phone, email=user.email,
        grade=final_profile.grade if final_profile else None,
        parent_user_id=final_profile.parent_user_id if final_profile else None,
        parent_username=parent_username,
        student_username=student_username,
        student_usernames=student_usernames,
        teachable_subjects=teachable_subjects,
        additional_subjects=final_profile.additional_subjects if final_profile else None,
    )


@router.patch("/users/{user_id}/active", response_model=UserWithProfileResponse)
async def set_user_active(
    user_id: int,
    payload: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Toggle a user's active status. Deactivating a student also deactivates their
    linked parent; reactivating the student brings that parent back."""
    result = await db.execute(
        select(User).where(User.id == user_id, User.school_id == current_admin.school_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.role == UserRole.admin:
        raise HTTPException(status_code=403, detail="Cannot modify admin account status.")

    user.is_active = payload.is_active
    if not payload.is_active:
        # Stop pushes to the deactivated account's phone (see push_recipients).
        user.fcm_token = None
    await _audit(db, current_admin.id,
                 "activate_user" if payload.is_active else "deactivate_user",
                 "user", user.id,
                 {"username": user.username, "is_active": payload.is_active})

    # Cascade: deactivating a student also deactivates their linked parent —
    # unless the parent has another child still active here.
    if user.role == UserRole.student and payload.is_active is False:
        profile_result = await db.execute(
            select(StudentProfile).where(StudentProfile.user_id == user_id)
        )
        profile = profile_result.scalar_one_or_none()
        other_active_children = 0
        if profile and profile.parent_user_id:
            other_active_children = (await db.execute(
                select(sqlfunc.count()).select_from(StudentProfile)
                .join(User, User.id == StudentProfile.user_id)
                .where(
                    StudentProfile.parent_user_id == profile.parent_user_id,
                    StudentProfile.user_id != user_id,
                    User.is_active == True,  # noqa: E712
                    User.deleted_at.is_(None),
                )
            )).scalar_one()
        if profile and profile.parent_user_id and not other_active_children:
            parent_result = await db.execute(
                select(User).where(User.id == profile.parent_user_id, User.deleted_at.is_(None))
            )
            parent = parent_result.scalar_one_or_none()
            if parent and parent.is_active:
                parent.is_active = False
                parent.fcm_token = None
                # Recorded as a cascade, so reactivating the child can undo it
                # without undoing a deactivation the admin made on purpose.
                await _audit(db, current_admin.id, "deactivate_user", "user", parent.id,
                             {"username": parent.username, "is_active": False,
                              "cascade_from_student": user.id})

    # Reactivating a student brings back the parent the cascade switched off.
    if user.role == UserRole.student and payload.is_active is True:
        parent_id = (await db.execute(
            select(StudentProfile.parent_user_id).where(StudentProfile.user_id == user_id)
        )).scalar_one_or_none()
        parent = None
        if parent_id:
            parent = (await db.execute(
                select(User).where(User.id == parent_id, User.deleted_at.is_(None),
                                   User.school_id == current_admin.school_id)
            )).scalar_one_or_none()
        if parent and not parent.is_active:
            last = (await db.execute(
                select(AuditLog.action, AuditLog.details)
                .where(AuditLog.target_type == "user", AuditLog.target_id == parent.id,
                       AuditLog.action.in_(("activate_user", "deactivate_user")))
                .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                .limit(1)
            )).first()
            if parent_follows_child_back(tuple(last) if last else None):
                parent.is_active = True
                await _audit(db, current_admin.id, "activate_user", "user", parent.id,
                             {"username": parent.username, "is_active": True,
                              "cascade_from_student": user.id})

    await db.commit()
    await db.refresh(user)

    profile_result2 = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    profile2 = profile_result2.scalar_one_or_none()

    return UserWithProfileResponse(
        id=user.id,
        username=user.username,
        role=user.role,
        is_active=user.is_active,
        is_approved=user.is_approved,
        created_at=user.created_at,
        deleted_at=user.deleted_at,
        grade=profile2.grade if profile2 else None,
        parent_user_id=profile2.parent_user_id if profile2 else None,
    )


@router.post("/users/{user_id}/approve", response_model=UserResponse)
async def approve_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Approve a pending user account."""
    # Row lock (QA 2026-12-12): approve and reject on the same request at once
    # gave approve a 500, or a 200 for an account the reject then deleted.
    # Whichever comes second now sees the first one's result.
    result = await db.execute(
        select(User).where(User.id == user_id, User.school_id == current_admin.school_id, User.deleted_at.is_(None))
        .with_for_update(of=User)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.is_approved:
        raise HTTPException(status_code=400, detail="User is already approved.")
    twin = await approved_lookalike(db, current_admin.school_id, user.username,
                                    exclude_user_id=user.id)
    if twin is not None:
        raise HTTPException(
            status_code=409,
            detail=(f'"{user.username}" looks the same as the existing account '
                    f'"{twin}". Reject this request, or rename it before approving.'),
        )

    user.is_approved = True
    await _audit(db, current_admin.id, "approve_user", "user", user.id,
                 {"username": user.username, "role": user.role})
    await db.commit()
    await db.refresh(user)

    # Notify the user that their account has been approved
    await redis_manager.publish({
        "target_type": "user",
        "user_id": user.id,
        "payload": {"event": "account_approved", "message": "Your account has been approved!"},
    })

    return user


@router.delete("/users/{user_id}/pending", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pending_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """
    Hard-delete a still-pending (not-yet-approved) user account.
    Used to reject sign-up requests outright and to clean up test data.
    """
    result = await db.execute(
        select(User).where(User.id == user_id, User.school_id == current_admin.school_id, User.deleted_at.is_(None))
        .with_for_update(of=User)  # see approve_user
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.role == UserRole.admin:
        raise HTTPException(status_code=403, detail="Cannot delete an admin account.")
    if user.is_approved:
        raise HTTPException(
            status_code=400,
            detail="User is already approved — use revoke instead.",
        )

    # Registering a student created their parent's account too. Deleted alone,
    # the student left a childless pending parent holding the username, and
    # the family's next try with a different parent MPIN was refused. Take the
    # parent as well while it is still pending and has no other child.
    # A pending parent may belong to a child already approved (approving a
    # student leaves the parent pending) or still waiting. Rejecting it alone
    # unlinked the child — the link is SET NULL — leaving a student with no
    # parent, which registration never allows. The bulk reject skips these.
    if user.role == UserRole.parent:
        children = (await db.execute(
            select(User.username, User.is_approved)
            .join(StudentProfile, StudentProfile.user_id == User.id)
            .where(StudentProfile.parent_user_id == user.id, User.deleted_at.is_(None))
            .order_by(User.username)
        )).all()
        if children:
            names = ", ".join(n for n, _ in children)
            hint = ("Approve this parent instead." if any(ok for _, ok in children)
                    else "Reject the student's request instead.")
            raise HTTPException(
                status_code=400,
                detail=f"This parent is linked to {names}, so it can't be rejected on its own. {hint}",
            )

    orphan_parent = None
    if user.role == UserRole.student:
        parent_id = (await db.execute(
            select(StudentProfile.parent_user_id).where(StudentProfile.user_id == user.id)
        )).scalar_one_or_none()
        if parent_id is not None:
            siblings = (await db.execute(
                select(sqlfunc.count()).select_from(StudentProfile).where(
                    StudentProfile.parent_user_id == parent_id,
                    StudentProfile.user_id != user.id,
                )
            )).scalar_one()
            parent = await db.get(User, parent_id)
            if parent is not None and not parent.is_approved and siblings == 0:
                orphan_parent = parent

    # Payments are linked with ON DELETE CASCADE, so rejecting a sign-up that
    # already had a payment recorded erased the payment too (2026-12-17).
    if (await db.execute(select(sqlfunc.count()).select_from(FeePayment).where(
            FeePayment.student_id == user.id))).scalar_one():
        raise HTTPException(
            status_code=400,
            detail="This student has fee payments recorded. Use Remove instead, "
                   "which keeps the payment history.",
        )
    await _audit(db, current_admin.id, "delete_pending_user", "user", user.id,
                 {"username": user.username, "role": user.role.value,
                  **({"with_parent": orphan_parent.username} if orphan_parent else {})})
    await db.delete(user)
    if orphan_parent is not None:
        await db.flush()
        await db.delete(orphan_parent)
    await db.commit()


@router.delete("/users/pending", status_code=status.HTTP_200_OK)
async def delete_all_pending_users(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Hard-delete every pending (not-yet-approved) user. Returns the count."""
    result = await db.execute(
        select(User).where(
            User.is_approved == False,
            User.school_id == current_admin.school_id,
            User.deleted_at.is_(None),
            User.role != UserRole.admin,
        ).with_for_update(of=User)  # an approve in flight isn't swept up
    )
    pending = result.scalars().all()
    # Approving a student leaves their parent pending; that parent belongs to an
    # approved student, not to the backlog. Deleting it unlinked the child
    # (the link is SET NULL) while the dialog promised approved users were not
    # affected.
    kept_parent_ids = {
        row[0] for row in (await db.execute(
            select(StudentProfile.parent_user_id)
            .join(User, User.id == StudentProfile.user_id)
            .where(
                StudentProfile.school_id == current_admin.school_id,
                StudentProfile.parent_user_id.is_not(None),
                User.is_approved == True,  # noqa: E712
                User.deleted_at.is_(None),
            )
        )).all()
    }
    # Never sweep up a sign-up with payments recorded: they would go with it.
    paid_ids = set((await db.execute(
        select(FeePayment.student_id).where(
            FeePayment.student_id.in_([u.id for u in pending])).distinct()
    )).scalars().all()) if pending else set()
    deleted = 0
    for user in pending:
        if user.id in kept_parent_ids or user.id in paid_ids:
            continue
        await _audit(db, current_admin.id, "delete_pending_user", "user", user.id,
                     {"username": user.username, "role": user.role.value, "bulk": True})
        await db.delete(user)
        deleted += 1
    await db.commit()
    return {"deleted": deleted}


@router.get("/users/{user_id}/upcoming-classes")
async def upcoming_classes(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """How many of a teacher's classes are today or later, so the app can warn
    before deactivating or removing them: those classes stay on the timetable
    with no teacher until someone is assigned (QA 2026-12-12)."""
    teacher = (await db.execute(
        select(User.id).where(User.id == user_id,
                              User.school_id == current_admin.school_id,
                              User.role == UserRole.teacher)
    )).scalar_one_or_none()
    if teacher is None:
        return {"count": 0}
    count = (await db.execute(
        select(sqlfunc.count()).select_from(TimetableSlot).where(
            TimetableSlot.school_id == current_admin.school_id,
            TimetableSlot.teacher_id == user_id,
            TimetableSlot.slot_date >= school_today(),
            TimetableSlot.is_holiday.is_(False),
        )
    )).scalar_one()
    return {"count": count}


@router.delete("/users/{user_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """
    Soft-delete (revoke) a user account.
    Sets deleted_at timestamp and deactivates the account.
    """
    result = await db.execute(
        select(User).where(User.id == user_id, User.school_id == current_admin.school_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.role == UserRole.admin:
        raise HTTPException(status_code=403, detail="Cannot revoke an admin account.")

    user.soft_delete()
    await _audit(db, current_admin.id, "revoke_user", "user", user.id,
                 {"username": user.username, "role": user.role})
    await db.commit()

    # Notify the user (if connected) that their account has been revoked
    await redis_manager.publish({
        "target_type": "user",
        "user_id": user.id,
        "payload": {"event": "account_revoked", "message": "Your account access has been revoked."},
    })


# ─── Teacher profiles (admin edits any teacher's bio + photo) ─────────────────
#
# The teacher can already edit their own bio + photo via /api/teacher/profile/*.
# These endpoints let admins do the same for any teacher — writing to the same
# columns so the student/parent faculty endpoints surface the change with no
# extra wiring.

@router.get("/teachers")
async def list_teachers_for_admin(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """List every approved teacher with their bio, photo, and subjects."""
    result = await db.execute(
        select(User, TeacherProfile)
        .outerjoin(TeacherProfile, TeacherProfile.user_id == User.id)
        .where(User.role == UserRole.teacher)
        .where(User.school_id == current_admin.school_id)
        .where(User.deleted_at == None)
        .where(User.is_approved.is_(True))  # sign-ups wait on the Users page
        .order_by(sqlfunc.lower(User.username), User.username)
    )
    return [
        {
            "id": user.id,
            "username": user.username,
            "is_active": user.is_active,
            "is_approved": user.is_approved,
            "profile_pic_url": user.profile_pic_url,
            "subjects": profile.teachable_subjects if profile else [],
            "bio": profile.bio if profile else None,
        }
        for user, profile in result.all()
    ]


@router.put("/teachers/{teacher_id}/bio")
async def admin_update_teacher_bio(
    teacher_id: int,
    payload: BioUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Admin updates a teacher's bio (max 500 chars)."""
    user_result = await db.execute(
        select(User).where(
            User.id == teacher_id,
            User.role == UserRole.teacher,
            User.school_id == current_admin.school_id,
            User.deleted_at == None,
        )
    )
    teacher = user_result.scalar_one_or_none()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")

    bio = payload.bio or ""
    profile_result = await db.execute(
        select(TeacherProfile).where(TeacherProfile.user_id == teacher_id)
    )
    profile = profile_result.scalar_one_or_none()
    if not profile:
        # Teacher exists but has no TeacherProfile row yet — create one.
        profile = TeacherProfile(
            user_id=teacher_id, teachable_subjects=[],
            school_id=current_admin.school_id,
        )
        db.add(profile)
        await db.flush()
    profile.bio = bio or None

    await _audit(db, current_admin.id, "update_teacher_bio", "user", teacher_id,
                 {"username": teacher.username})
    await db.commit()
    return {"id": teacher_id, "bio": profile.bio}


@router.post("/teachers/{teacher_id}/photo", status_code=status.HTTP_200_OK)
async def admin_upload_teacher_photo(
    teacher_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Admin uploads or replaces a teacher's profile picture."""
    user_result = await db.execute(
        select(User).where(
            User.id == teacher_id,
            User.role == UserRole.teacher,
            User.school_id == current_admin.school_id,
            User.deleted_at == None,
        )
    )
    teacher = user_result.scalar_one_or_none()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")

    reject_if_oversize(file)
    raw = await file.read()
    file_bytes, ext = await run_cpu(validate_and_strip_exif, raw, file.filename or "upload")
    bucket = "mindforge-profiles"
    key = storage_service.profile_object_key(f"profiles/teacher/{teacher_id}", ext)
    await storage_service.upload_file(bucket, key, file_bytes)
    public_url = storage_service.get_public_url(bucket, key)

    old_url = teacher.profile_pic_url
    teacher.profile_pic_url = public_url
    await _audit(db, current_admin.id, "update_teacher_photo", "user", teacher_id,
                 {"username": teacher.username})
    await db.commit()
    await storage_service.delete_by_media_url(old_url)
    return {"id": teacher_id, "profile_pic_url": public_url}


# ─── Audit log ────────────────────────────────────────────────────────────────

@router.get("/audit-log")
async def get_audit_log(
    action: Optional[str] = Query(None, description="Filter by action name"),
    target_type: Optional[str] = Query(None),
    target_id: Optional[int] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Return admin audit log entries, newest first."""
    from sqlalchemy import desc
    query = select(AuditLog).where(
        AuditLog.school_id == current_admin.school_id
    ).order_by(desc(AuditLog.created_at))
    if action:
        query = query.where(AuditLog.action == action)
    if target_type:
        query = query.where(AuditLog.target_type == target_type)
    if target_id is not None:
        query = query.where(AuditLog.target_id == target_id)
    result = await db.execute(query.offset(offset).limit(limit))
    rows = result.scalars().all()
    return [
        {
            "id": r.id,
            "admin_id": r.admin_id,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "details": r.details,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def _was_a_student():
    """Approved, or has records: Close Year un-approves the accounts it
    removes, so last year's class can't be told from sign-ups never approved
    except by what they left behind."""
    from sqlalchemy import exists
    return or_(
        User.is_approved == True,  # noqa: E712
        exists().where(Attendance.student_id == User.id),
        exists().where(Grade.student_id == User.id),
        exists().where(FeePayment.student_id == User.id),
    )


async def _fee_year_students(db: AsyncSession, school_id: int, academic_year: str):
    """(User, StudentProfile) rows whose fees belong to `academic_year`.

    The fee summary and pending-fees report always listed this year's students,
    so choosing last year in the year menu set last year's fee against this
    year's students and this year's payments, and left out last year's class
    (whom Close Year removed). A past year now lists the students who joined in
    it, removed or not; each account's payments are its own year's.
    """
    year = (await db.execute(
        select(AcademicYear).where(
            AcademicYear.school_id == school_id,
            AcademicYear.year_label == academic_year,
        )
        # Older schools can have two years with one label (#30): take the
        # current one, else the latest, not whichever row comes first.
        .order_by(AcademicYear.is_current.desc(), AcademicYear.id.desc())
    )).scalars().first()
    conditions = [User.role == UserRole.student, User.school_id == school_id]
    if year is None or year.is_current:
        conditions += [User.deleted_at.is_(None), User.is_approved == True]  # noqa: E712
    else:
        conditions += [User.academic_year_id == year.id, _was_a_student()]
    return (await db.execute(
        select(User, StudentProfile)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .where(*conditions)
        .order_by(StudentProfile.grade, User.username)
    )).all()


async def _refuse_fee_below_paid(db: AsyncSession, school_id: int, academic_year: str,
                                 grade: int, fee: dict, *, deleting: bool = False) -> None:
    """400 when a grade's fee for a year would be less than a student of that
    year and grade has already paid (see fee_math.overpaid_under)."""
    rows = [(u, p) for u, p in await _fee_year_students(db, school_id, academic_year)
            if p.grade == grade]
    if not rows:
        return
    paid = dict((await db.execute(
        select(FeePayment.student_id, sqlfunc.coalesce(sqlfunc.sum(FeePayment.amount), 0))
        .where(FeePayment.school_id == school_id,
               FeePayment.student_id.in_([u.id for u, _ in rows]))
        .group_by(FeePayment.student_id)
    )).all())
    over = overpaid_under(
        fee, [(u.username, p.additional_subjects, float(paid.get(u.id, 0))) for u, p in rows])
    if over:
        name, total, got = over[0]
        others = f" and {len(over) - 1} more" if len(over) > 1 else ""
        if deleting:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"{name}{others} already paid ₹{inr(got)} towards this fee, "
                    f"so it can't be deleted. Correct their payments first."
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"{name}{others} already paid ₹{inr(got)}, more than the new "
                f"total of ₹{inr(total)}. Correct their payments first, or "
                f"keep the fee at ₹{inr(got)} or more."
            ),
        )


# ─── Fee Summary (all students) ───────────────────────────────────────────────

@router.get("/fees/summary")
async def get_all_fee_summaries(
    academic_year: str = Query(..., max_length=20),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Get fee summary for every student — total due, paid, and balance."""
    # Get all approved students with profiles
    rows = await _fee_year_students(db, current_admin.school_id, academic_year)

    student_ids = [user.id for user, _ in rows]
    grades = {profile.grade for _, profile in rows}

    # Batch fetch: one query for all fee structures, one for all payments
    fs_result = await db.execute(
        select(FeeStructure).where(
            FeeStructure.academic_year == academic_year,
            FeeStructure.school_id == current_admin.school_id,
            FeeStructure.grade.in_(grades),
        )
    )
    fee_structures: dict[int, FeeStructure] = {fs.grade: fs for fs in fs_result.scalars().all()}

    payments_result = await db.execute(
        select(FeePayment)
        .where(FeePayment.student_id.in_(student_ids))
        .order_by(FeePayment.paid_at.desc())
    )
    all_payments = payments_result.scalars().all()
    payments_by_student: dict[int, list] = {}
    for p in all_payments:
        payments_by_student.setdefault(p.student_id, []).append(p)

    summaries = []
    for user, profile in rows:
        fs = fee_structures.get(profile.grade)
        if fs:
            total_fee = total_fee_for(
                base_amount=fs.base_amount,
                economics_fee=fs.economics_fee,
                computer_fee=fs.computer_fee,
                ai_fee=fs.ai_fee,
                additional_subjects=profile.additional_subjects,
            )
        else:
            total_fee = 0.0

        payments = payments_by_student.get(user.id, [])
        total_paid = round(sum(float(p.amount) for p in payments), 2)

        summaries.append({
            "student_id": user.id,
            "username": user.username,
            "grade": profile.grade,
            "academic_year": academic_year,
            "total_fee": total_fee,
            "total_paid": total_paid,
            "balance_due": balance_due(total_fee, total_paid),
            "refund_due": refund_due(total_fee, total_paid, fee_set=fs is not None),
            "payments": [
                {
                    "id": p.id,
                    "amount": float(p.amount),
                    "paid_at": p.paid_at.isoformat(),
                    "notes": p.notes,
                }
                for p in payments
            ],
        })

    return summaries


# ─── Fee Structure ─────────────────────────────────────────────────────────────

_FEE_PARTS = {"base_amount", "economics_fee", "computer_fee", "ai_fee"}


@router.get("/fees/structure", response_model=List[FeeStructureResponse])
async def get_fee_structures(
    academic_year: Optional[str] = Query(None, max_length=20),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Get all fee structures, optionally filtered by academic year."""
    query = select(FeeStructure).where(
        FeeStructure.school_id == current_admin.school_id
    )
    if academic_year:
        query = query.where(FeeStructure.academic_year == academic_year)
    result = await db.execute(query.order_by(FeeStructure.academic_year, FeeStructure.grade))
    return result.scalars().all()


@router.post("/fees/structure", response_model=FeeStructureResponse, status_code=status.HTTP_201_CREATED)
async def create_fee_structure(
    payload: FeeStructureCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Create a fee structure for a grade and academic year."""
    await require_grade_offered(db, current_admin.school_id, payload.grade)
    # Check for duplicate
    existing = await db.execute(
        select(FeeStructure).where(
            FeeStructure.grade == payload.grade,
            FeeStructure.school_id == current_admin.school_id,
            FeeStructure.academic_year == payload.academic_year,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Fee structure for this grade/year already exists.")
    # Payments recorded before the fee was set count too.
    await _refuse_fee_below_paid(
        db, current_admin.school_id, payload.academic_year, payload.grade,
        payload.model_dump(include=_FEE_PARTS))

    structure = FeeStructure(**payload.model_dump(), school_id=current_admin.school_id)
    db.add(structure)
    await _audit(db, current_admin.id, "create_fee_structure", "fee_structure", None,
                 jsonable_encoder(payload.model_dump()))
    try:
        await db.commit()
    except IntegrityError:
        # Created by a request running at the same moment (uq_fee_structure_school).
        await db.rollback()
        raise HTTPException(status_code=409, detail="Fee structure for this grade/year already exists.")
    await db.refresh(structure)
    return structure


@router.put("/fees/structure/{structure_id}", response_model=FeeStructureResponse)
async def update_fee_structure(
    structure_id: int,
    payload: FeeStructureUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Update a fee structure."""
    # Locked like a payment's overpayment check, so a fee cut and a payment
    # can't each pass against the other's old figure.
    result = await db.execute(select(FeeStructure).where(FeeStructure.id == structure_id, FeeStructure.school_id == current_admin.school_id).with_for_update())
    structure = result.scalar_one_or_none()
    if not structure:
        raise HTTPException(status_code=404, detail="Fee structure not found.")

    await _refuse_fee_below_paid(
        db, current_admin.school_id, structure.academic_year, structure.grade,
        {k: getattr(structure, k) if v is None else v
         for k, v in payload.model_dump(include=_FEE_PARTS).items()})

    changes = {}
    for field, value in payload.model_dump(exclude_none=True).items():
        old = getattr(structure, field)
        if old != value:
            changes[field] = {"before": old, "after": value}
        setattr(structure, field, value)
    if changes:
        await _audit(db, current_admin.id, "update_fee_structure", "fee_structure",
                     structure.id, jsonable_encoder({
                         "grade": structure.grade,
                         "academic_year": structure.academic_year,
                         "changes": changes}))
    await db.commit()
    await db.refresh(structure)
    return structure


@router.delete("/fees/structure/{structure_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_fee_structure(
    structure_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Delete a fee structure by ID."""
    # Deleting is cutting the fee to nothing: it used to go through after
    # families had paid, leaving "₹600 paid, no fee set" with the money shown
    # as owed back nowhere. Locked like the fee edit, against a payment racing it.
    result = await db.execute(select(FeeStructure).where(FeeStructure.id == structure_id, FeeStructure.school_id == current_admin.school_id).with_for_update())
    structure = result.scalar_one_or_none()
    if not structure:
        raise HTTPException(status_code=404, detail="Fee structure not found.")
    await _refuse_fee_below_paid(
        db, current_admin.school_id, structure.academic_year, structure.grade,
        {k: 0.0 for k in _FEE_PARTS}, deleting=True)
    await _audit(db, current_admin.id, "delete_fee_structure", "fee_structure", structure_id,
                 {"grade": structure.grade, "total_amount": float(structure.total_amount)})
    await db.delete(structure)
    await db.commit()


async def _announce_fee_change(
    db: AsyncSession,
    student_id: int,
    *,
    action: str,
    amount: float,
    notes: Optional[str] = None,
) -> None:
    """Tell the student and their parent that the fee ledger changed.

    One event name for a payment recorded, corrected or deleted: both apps
    refetch the fee summary on `fee_payment_recorded`, and `action` says which
    it was. Addressed to the family only — fees are nobody else's business.
    """
    parent_id = (await db.execute(
        select(StudentProfile.parent_user_id).where(
            StudentProfile.user_id == student_id
        )
    )).scalar_one_or_none()
    await publish_to_users(
        [student_id, parent_id],
        {
            "event": "fee_payment_recorded",
            "action": action,
            "amount": float(amount),
            "notes": notes,
        },
    )


@router.put("/fees/payments/{payment_id}", response_model=FeePaymentResponse)
async def update_fee_payment(
    payment_id: int,
    payload: FeePaymentUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Update the amount and/or notes of an existing fee payment."""
    result = await db.execute(select(FeePayment).where(FeePayment.id == payment_id, FeePayment.school_id == current_admin.school_id))
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found.")
    profile = (await db.execute(
        select(StudentProfile).where(
            StudentProfile.user_id == payment.student_id,
            StudentProfile.school_id == current_admin.school_id,
        )
    )).scalar_one_or_none()
    if profile is not None:
        await _refuse_overpayment(db, current_admin.school_id, profile,
                                  payload.amount, exclude_payment_id=payment.id)
    payment.amount = payload.amount
    payment.notes = payload.notes
    payment.updated_by_admin_id = current_admin.id
    await _audit(db, current_admin.id, "update_fee_payment", "fee_payment", payment_id,
                 {"student_id": payment.student_id, "amount": float(payload.amount),
                  "notes": payload.notes})
    await db.commit()
    await db.refresh(payment)
    await _announce_fee_change(
        db, payment.student_id, action="updated",
        amount=payment.amount, notes=payment.notes,
    )
    return payment


@router.delete("/fees/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_fee_payment(
    payment_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Delete a fee payment entry."""
    result = await db.execute(select(FeePayment).where(FeePayment.id == payment_id, FeePayment.school_id == current_admin.school_id))
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found.")
    await _audit(db, current_admin.id, "delete_fee_payment", "fee_payment", payment_id,
                 {"student_id": payment.student_id, "amount": float(payment.amount)})
    student_id, amount = payment.student_id, payment.amount
    await db.delete(payment)
    await db.commit()
    await _announce_fee_change(db, student_id, action="deleted", amount=amount)


async def _refuse_overpayment(db: AsyncSession, school_id: int, profile,
                              amount: float, exclude_payment_id=None) -> None:
    """400 when `amount` would take the student past their total fee (J-11).

    Only guards when a fee structure exists for the student's grade in the
    current year; with no structure there is no known total to exceed.
    `exclude_payment_id` leaves out the payment being edited, so changing a
    payment is checked like recording it (editing used to bypass this).
    """
    year_label = (await db.execute(
        select(AcademicYear.year_label).where(
            AcademicYear.is_current == True,  # noqa: E712
            AcademicYear.school_id == school_id,
        )
    )).scalar_one_or_none()
    if not year_label:
        return
    fs = (await db.execute(
        select(FeeStructure).where(
            FeeStructure.academic_year == year_label,
            FeeStructure.school_id == school_id,
            FeeStructure.grade == profile.grade,
        # Locked until the caller commits: two payments recorded at the same
        # moment each passed this check against the same total and together
        # overpaid (2 x 30,000 on a 42,000 fee). The second now waits, and
        # its sum below sees the first. A fee edit takes the same lock.
        ).with_for_update()
    )).scalar_one_or_none()
    if fs is None:
        return
    total_fee = total_fee_for(
        base_amount=fs.base_amount,
        economics_fee=fs.economics_fee,
        computer_fee=fs.computer_fee,
        ai_fee=fs.ai_fee,
        additional_subjects=profile.additional_subjects,
    )
    paid_q = select(sqlfunc.coalesce(sqlfunc.sum(FeePayment.amount), 0)).where(
        FeePayment.student_id == profile.user_id,
        FeePayment.school_id == school_id,
    )
    if exclude_payment_id is not None:
        paid_q = paid_q.where(FeePayment.id != exclude_payment_id)
    total_paid = float((await db.execute(paid_q)).scalar_one() or 0)
    if would_overpay(total_fee, total_paid, amount):
        outstanding = balance_due(total_fee, total_paid)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "This fee is already paid in full." if outstanding <= 0 else
                f"Payment exceeds the outstanding balance of "
                f"₹{inr(outstanding)}. Enter ₹{inr(outstanding)} or less."
            ),
        )


@router.post("/fees/payments", response_model=FeePaymentResponse, status_code=status.HTTP_201_CREATED)
async def record_fee_payment(
    payload: FeePaymentCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    """Record a fee payment for a student.
    Include X-Idempotency-Key (UUID) to prevent accidental duplicate payments.
    """
    # Cross-school guard: only record payments for this school's students.
    target = await db.execute(
        select(StudentProfile).where(
            StudentProfile.user_id == payload.student_id,
            StudentProfile.school_id == current_admin.school_id,
        )
    )
    profile = target.scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    # A sign-up still waiting for approval can be rejected, which deletes it
    # outright, and the payment with it (2026-12-17).
    student = await db.get(User, payload.student_id)
    if student is None or not student.is_approved:
        raise HTTPException(
            status_code=400,
            detail="Approve this student before recording a payment.",
        )

    # J-11: refuse a payment that would take the student past their total fee.
    # Overpayment used to be accepted silently (the balance just clamped to ₹0),
    # hiding data-entry slips like an extra zero. We only guard when a fee
    # structure exists for the student's grade in the current year — with no
    # structure there is no known total to exceed.
    await _refuse_overpayment(db, current_admin.school_id, profile,
                              payload.amount)

    payment = FeePayment(
        student_id=payload.student_id,
        amount=payload.amount,
        notes=payload.notes,
        updated_by_admin_id=current_admin.id,
        school_id=current_admin.school_id,
        **({"paid_at": payload.paid_at} if payload.paid_at else {}),
    )
    db.add(payment)
    await _audit(db, current_admin.id, "record_fee_payment", "fee_payment", None,
                 {"student_id": payload.student_id, "amount": float(payload.amount),
                  "notes": payload.notes})
    # Claimed here, after every check and just before the save: claimed at
    # the top, a refused request (an overpayment, a period the day doesn't
    # have) used the key up, and the corrected retry with the same key was
    # told "already recorded" though nothing was saved (2026-12-17).
    idem_key = f"fee:{current_admin.id}:{x_idempotency_key}" if x_idempotency_key else None
    if idem_key and not await redis_manager.consume_idempotency_key(idem_key):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate request: this payment was already recorded.",
        )
    try:
        await db.commit()
    except Exception:
        if idem_key:
            await redis_manager.release_idempotency_key(idem_key)
        raise
    await db.refresh(payment)

    await _announce_fee_change(
        db, payload.student_id, action="recorded",
        amount=payload.amount, notes=payload.notes,
    )

    return payment


# ─── Payment Info (bank/UPI) ──────────────────────────────────────────────────

@router.get("/fees/payment-info", response_model=list[PaymentInfoResponse])
async def get_payment_info(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Get all payment options (up to 3 slots)."""
    result = await db.execute(
        select(PaymentInfo)
        .where(PaymentInfo.school_id == current_admin.school_id)
        .order_by(PaymentInfo.slot)
    )
    return result.scalars().all()


@router.put("/fees/payment-info/{slot}", response_model=PaymentInfoResponse)
async def update_payment_info(
    slot: int,
    payload: PaymentInfoCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Update or create a payment option by slot (1, 2, or 3)."""
    if slot not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="Slot must be 1, 2, or 3.")
    # Only the fields sent: the app saves the bank details without the QR code,
    # which is uploaded separately, and writing every field erased it. One
    # upsert, so two saves at once cannot both insert the slot.
    fields = payload.model_dump(exclude_unset=True)
    # Where parents send fees: a changed account or UPI ID is the first thing
    # to check after a payment goes astray, so record before and after.
    old = (await db.execute(select(PaymentInfo).where(
        PaymentInfo.school_id == current_admin.school_id,
        PaymentInfo.slot == slot,
    ))).scalar_one_or_none()
    # A bank transfer needs both the account number and the IFSC: an account
    # saved without one was shown to parents as a way to pay (QA 2026-12-16).
    from app.core.payment_details import bank_pair_problem
    problem = bank_pair_problem(fields, old)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    changes = {
        k: {"before": getattr(old, k, None) if old else None, "after": v}
        for k, v in fields.items()
        if (getattr(old, k, None) if old else None) != v
    }
    if changes:
        await _audit(db, current_admin.id, "update_payment_info", "payment_info",
                     slot, {"slot": slot, "changes": changes})
    stmt = pg_insert(PaymentInfo).values(slot=slot, school_id=current_admin.school_id, **fields)
    stmt = stmt.on_conflict_do_update(
        index_elements=["school_id", "slot"],
        set_={**{k: stmt.excluded[k] for k in fields}, "updated_at": sqlfunc.now()},
    ).returning(PaymentInfo.id)
    info_id = (await db.execute(stmt)).scalar_one()
    await db.commit()
    return await db.get(PaymentInfo, info_id, populate_existing=True)


@router.post("/fees/payment-info/{slot}/qr", response_model=PaymentInfoResponse)
async def upload_qr_code(
    slot: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Upload a QR code image for a specific payment slot."""
    if slot not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="Slot must be 1, 2, or 3.")
    # The same checks as the school logo: an image, under the size cap, EXIF
    # stripped. This took any file of any size.
    reject_if_oversize(file)
    file_bytes, ext = await run_cpu(validate_and_strip_exif, await file.read(), file.filename or "upload")
    bucket = "mindforge-profiles"
    # Namespaced by school, and a new name every upload: the old fixed name kept
    # the URL the same, so an app that had cached the old QR kept showing it.
    key = storage_service.profile_object_key(
        f"payment/{current_admin.school_id}/slot{slot}", ext)
    await storage_service.upload_file(bucket, key, file_bytes)
    url = storage_service.get_public_url(bucket, key)

    result = await db.execute(select(PaymentInfo).where(
        PaymentInfo.slot == slot,
        PaymentInfo.school_id == current_admin.school_id,
    ))
    info = result.scalar_one_or_none()
    old_url = None
    if not info:
        info = PaymentInfo(slot=slot, qr_code_url=url, school_id=current_admin.school_id)
        db.add(info)
    else:
        old_url = info.qr_code_url
        info.qr_code_url = url
    await _audit(db, current_admin.id, "update_payment_qr", "payment_info", slot,
                 {"slot": slot, "before": old_url, "after": url})
    await db.commit()
    await db.refresh(info)
    await _delete_old_qr(old_url)
    return info


async def _delete_old_qr(old: Optional[str]) -> None:
    """Remove the QR an upload replaced — a media URL, or the "bucket/key" that
    uploads stored before 2026-10-16."""
    if old and not old.startswith("http") and "/" in old:
        old = storage_service.get_public_url(*old.split("/", 1))
    await storage_service.delete_by_media_url(old)


# ─── Timetable Config ─────────────────────────────────────────────────────────

@router.get("/timetable/config", response_model=Optional[TimetableConfigResponse])
async def get_timetable_config(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Get the current timetable configuration."""
    result = await db.execute(
        select(TimetableConfig)
        .where(TimetableConfig.school_id == current_admin.school_id)
        .order_by(TimetableConfig.id.desc())
    )
    return result.scalars().first()


def _period_times_json(payload: TimetableConfigCreate):
    """Validated period times as plain dicts for the JSON column."""
    if payload.period_times is None:
        return None
    return [pt.model_dump() for pt in payload.period_times]


@router.put("/timetable/config", response_model=TimetableConfigResponse)
async def update_timetable_config(
    payload: TimetableConfigCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Update or create this school's timetable configuration."""
    # Lock the school first (QA 2026-12-12): two first-time saves at once each
    # created a configuration, and with two every student's timetable failed.
    # Migration 046 also makes it one per school in the database.
    await db.execute(
        select(School.id).where(School.id == current_admin.school_id).with_for_update()
    )
    result = await db.execute(
        select(TimetableConfig)
        .where(TimetableConfig.school_id == current_admin.school_id)
        .order_by(TimetableConfig.id.desc())
    )
    config = result.scalars().first()
    if config:
        config.periods_per_day = payload.periods_per_day
        config.enable_weekends = payload.enable_weekends
        config.period_times = _period_times_json(payload)
        config.created_by_admin_id = current_admin.id
    else:
        config = TimetableConfig(
            periods_per_day=payload.periods_per_day,
            enable_weekends=payload.enable_weekends,
            period_times=_period_times_json(payload),
            created_by_admin_id=current_admin.id,
            school_id=current_admin.school_id,
        )
        db.add(config)
    # Periods past the new count no longer exist. The teacher's screens draw
    # only `periods_per_day`, so a slot beyond it could not be seen, deleted or
    # have attendance taken, yet the attendance step still expected it. Past
    # days keep theirs: that is what was taught.
    cut = await db.execute(
        delete(TimetableSlot).where(
            TimetableSlot.school_id == current_admin.school_id,
            TimetableSlot.period_number > payload.periods_per_day,
            TimetableSlot.slot_date >= school_today(),
        )
    )
    if cut.rowcount:
        # Lessons were deleted school-wide; leave a record of it.
        await _audit(db, current_admin.id, "cut_timetable_periods", "timetable", None,
                     {"periods_per_day": payload.periods_per_day, "slots": cut.rowcount})
    await db.commit()
    await db.refresh(config)
    from app.core.cache import invalidate_timetable_config
    await invalidate_timetable_config(current_admin.school_id)

    # Broadcast the timetable-config change to this school only. `broadcast`
    # fans out to every socket on the instance, which leaks the event to other
    # tenants; scope it to the admin's school.
    await publish_to_school(
        db,
        school_id=current_admin.school_id,
        payload={
            "event": "timetable_config_updated",
            "periods_per_day": payload.periods_per_day,
        },
    )
    if cut.rowcount:
        # Open timetable screens must drop the removed periods.
        await publish_to_school(db, school_id=current_admin.school_id,
                                payload={"event": "timetable_updated", "grade": None,
                                         "deleted": True})

    return config


@router.delete("/timetable/slots", status_code=status.HTTP_200_OK)
async def clear_all_timetable_slots(
    grade: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Delete all timetable slots (or only for a specific grade if provided)."""
    from sqlalchemy import delete as sql_delete
    on_grade = () if grade is None else (TimetableSlot.grade == grade,)
    were = await holidays_among(db, current_admin.school_id, *on_grade)
    base = sql_delete(TimetableSlot).where(
        TimetableSlot.school_id == current_admin.school_id
    )
    if grade is not None:
        cleared = await db.execute(base.where(TimetableSlot.grade == grade))
    else:
        cleared = await db.execute(base)
    await _audit(db, current_admin.id, "clear_timetable_slots", "timetable", grade,
                 {"grade": grade, "slots": cleared.rowcount})
    await db.commit()
    await sync_lifted(db, current_admin.school_id, were)
    if cleared.rowcount:
        # Like a teacher deleting a day: open screens must drop the periods.
        payload = {"event": "timetable_updated", "grade": grade, "deleted": True}
        if grade is None:
            await publish_to_school(db, school_id=current_admin.school_id, payload=payload)
        else:
            await publish_to_grade(db, school_id=current_admin.school_id, grade=grade,
                                   include_staff=True, payload=payload)
    return {"message": "Timetable slots cleared." if grade is None else f"Timetable slots for grade {grade} cleared."}


# ─── Academic Year ─────────────────────────────────────────────────────────────

@router.get("/academic-years", response_model=List[dict])
async def get_academic_years(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """List all academic years with user counts."""
    result = await db.execute(
        select(AcademicYear)
        .where(AcademicYear.school_id == current_admin.school_id)
        .order_by(AcademicYear.started_at.desc())
    )
    years = result.scalars().all()

    output = []
    for y in years:
        # Count users registered during this year
        count_result = await db.execute(
            select(sqlfunc.count(User.id)).where(
                User.academic_year_id == y.id,
                User.school_id == current_admin.school_id,
                User.role != UserRole.admin,
            )
        )
        total = count_result.scalar() or 0

        # Count by role
        for_role = {}
        for role in (UserRole.student, UserRole.teacher, UserRole.parent):
            r = await db.execute(
                select(sqlfunc.count(User.id)).where(
                    User.academic_year_id == y.id,
                    User.school_id == current_admin.school_id,
                    User.role == role,
                )
            )
            for_role[role.value] = r.scalar() or 0

        output.append({
            "id": y.id,
            "year_label": y.year_label,
            "is_current": y.is_current,
            "started_at": y.started_at.isoformat(),
            "ended_at": y.ended_at.isoformat() if y.ended_at else None,
            "total_users": total,
            "students": for_role.get("student", 0),
            "teachers": for_role.get("teacher", 0),
            "parents": for_role.get("parent", 0),
        })
    return output


@router.get("/academic-years/current", response_model=Optional[dict])
async def get_current_academic_year(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Return the currently active academic year, or null if none set."""
    result = await db.execute(
        select(AcademicYear).where(
            AcademicYear.is_current == True,
            AcademicYear.school_id == current_admin.school_id,
        )
    )
    y = result.scalar_one_or_none()
    if not y:
        return None
    used_labels = set((await db.execute(
        select(AcademicYear.year_label).where(
            AcademicYear.school_id == current_admin.school_id
        )
    )).scalars().all())
    unpaid_students, unpaid_total = await _unpaid_fees(
        db, current_admin.school_id, y.year_label
    )
    return {
        "id": y.id,
        "year_label": y.year_label,
        "is_current": y.is_current,
        "started_at": y.started_at.isoformat(),
        "ended_at": y.ended_at.isoformat() if y.ended_at else None,
        # What Close Year would name the next year, so the admin is told
        # before confirming (#30).
        "next_year_label": next_year_label(
            y.year_label, school_year_start(school_today()), used_labels
        ),
        # What Close Year would leave behind (J-25): students who still owe
        # fees drop off the Payments list once they're removed, and tests
        # still open lose the students who would take them.
        "unpaid_students": unpaid_students,
        "unpaid_total": unpaid_total,
        "open_tests": await _open_test_count(db, current_admin.school_id),
    }


async def _unpaid_fees(db: AsyncSession, school_id: int, year_label: str):
    """(students with a balance, total outstanding) for this year's fees."""
    rows = (await db.execute(
        select(User.id, StudentProfile.grade, StudentProfile.additional_subjects)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .where(User.role == UserRole.student, User.deleted_at.is_(None),
               User.is_approved == True,
               User.school_id == school_id)
    )).all()
    if not rows:
        return 0, 0.0
    structures = {fs.grade: fs for fs in (await db.execute(
        select(FeeStructure).where(
            FeeStructure.academic_year == year_label,
            FeeStructure.school_id == school_id,
        )
    )).scalars().all()}
    paid = dict((await db.execute(
        select(FeePayment.student_id, sqlfunc.sum(FeePayment.amount))
        .where(FeePayment.student_id.in_([r.id for r in rows]))
        .group_by(FeePayment.student_id)
    )).all())
    count, total = 0, 0.0
    for student_id, grade, subjects in rows:
        fs = structures.get(grade)
        if fs is None:
            continue
        owed = balance_due(
            total_fee_for(
                base_amount=fs.base_amount,
                economics_fee=fs.economics_fee,
                computer_fee=fs.computer_fee,
                ai_fee=fs.ai_fee,
                additional_subjects=subjects,
            ),
            float(paid.get(student_id) or 0),
        )
        if owed > 0:
            count += 1
            total += owed
    return count, round(total, 2)


async def _open_test_count(db: AsyncSession, school_id: int) -> int:
    """Published tests in this school whose window hasn't closed."""
    now = datetime.now(timezone.utc)
    return (await db.execute(
        select(sqlfunc.count(Test.id))
        .where(Test.school_id == school_id,
               Test.is_published == True,
               (Test.expires_at.is_(None)) | (Test.expires_at > now))
    )).scalar_one()


@router.get("/academic-years/{year_id}/users", response_model=List[UserWithProfileResponse])
async def get_users_by_year(
    year_id: int,
    role: Optional[UserRole] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Return all users (any status) that belonged to a specific academic year."""
    query = (
        select(User, StudentProfile)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .where(User.academic_year_id == year_id,
               User.school_id == current_admin.school_id,
               User.role != UserRole.admin)
    )
    if role:
        query = query.where(User.role == role)
    result = await db.execute(query.order_by(User.role, User.username))
    rows = result.all()
    return [
        UserWithProfileResponse(
            id=u.id, username=u.username, role=u.role,
            is_active=u.is_active, is_approved=u.is_approved,
            created_at=u.created_at, deleted_at=u.deleted_at,
            grade=p.grade if p else None,
            parent_user_id=p.parent_user_id if p else None,
        )
        for u, p in rows
    ]


async def _lock_school_years(db: AsyncSession, school_id: int) -> None:
    """Hold the school's row until this transaction ends.

    Starting or closing a year reads the current year and then writes. Two at
    once — a second tap while a close is still running, or two admins — both
    read the same year, so each created a current year of its own, and
    registration failed for the whole school from then on. Taking the school
    row first makes the second wait for the first and then see what it did.
    (uq_academic_year_current, migration 040, refuses a second current year
    outright.)
    """
    await db.execute(select(School.id).where(School.id == school_id).with_for_update())


@router.post("/academic-years/new", response_model=dict, status_code=status.HTTP_201_CREATED)
async def start_new_academic_year(
    expected_year_id: Optional[int] = Query(
        None, description="The current year the admin is closing (from the screen)."),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """
    Start a new academic year:
    1. Close the current year (set ended_at).
    2. Soft-delete all non-admin users so they must re-register.
    3. Clear timetable slots.
    4. Create a new AcademicYear record marked as current.
    """
    await _lock_school_years(db, current_admin.school_id)
    now = datetime.now(timezone.utc)

    # 1. Close current year if one exists (this school only)
    current_result = await db.execute(
        select(AcademicYear).where(
            AcademicYear.is_current == True,
            AcademicYear.school_id == current_admin.school_id,
        )
    )
    current_year = current_result.scalar_one_or_none()
    # A double tap ran this twice back to back (the lock only serialises it):
    # the second call closed the year the first had just opened, skipping a
    # year (2026-27 -> 2028-29). Refuse when the caller named a different year,
    # or — for older apps that don't send one — when the current year is
    # seconds old.
    if current_year is not None:
        if expected_year_id is not None and expected_year_id != current_year.id:
            raise HTTPException(
                status_code=409,
                detail="That academic year has already been closed. Refresh to see the new one.",
            )
        started = current_year.started_at
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if started is not None and (now - started).total_seconds() < NEW_YEAR_MIN_AGE_SECONDS:
            raise HTTPException(
                status_code=409,
                detail="A new academic year was just started. Refresh to see it.",
            )
    if current_year:
        current_year.is_current = False
        current_year.ended_at = now

    # 2. Soft-delete all non-admin users *in this school* — never other schools'.
    non_admin_result = await db.execute(
        select(User).where(
            User.role != UserRole.admin,
            User.school_id == current_admin.school_id,
            User.deleted_at.is_(None),
        )
    )
    removed = 0
    for user in non_admin_result.scalars().all():
        user.deleted_at = now
        user.is_active = False
        user.is_approved = False
        user.fcm_token = None
        removed += 1

    # 3. Clear this school's timetable slots (fresh slate for new year)
    slots_result = await db.execute(
        select(TimetableSlot).where(
            TimetableSlot.school_id == current_admin.school_id
        )
    )
    for slot in slots_result.scalars().all():
        await db.delete(slot)

    # 4. Create new academic year
    used_labels = set((await db.execute(
        select(AcademicYear.year_label).where(
            AcademicYear.school_id == current_admin.school_id
        )
    )).scalars().all())
    new_label = next_year_label(
        current_year.year_label if current_year else None,
        school_year_start(school_today()), used_labels
    )
    new_year = AcademicYear(
        year_label=new_label,
        is_current=True,
        started_at=now,
        started_by_admin_id=current_admin.id,
        school_id=current_admin.school_id,
    )
    db.add(new_year)

    # 5. Carry each grade's fee into the new year — the dialog promises the
    # fee structure is kept, and fees are stored per year.
    carried = 0
    for fs in fees_to_carry((await db.execute(
        select(FeeStructure).where(FeeStructure.school_id == current_admin.school_id)
    )).scalars().all(), new_label):
        db.add(FeeStructure(
            academic_year=new_label, grade=fs.grade, base_amount=fs.base_amount,
            economics_fee=fs.economics_fee, computer_fee=fs.computer_fee,
            ai_fee=fs.ai_fee, school_id=current_admin.school_id,
        ))
        carried += 1
    await _audit(db, current_admin.id, "close_academic_year", "academic_year",
                 current_year.id if current_year else None, {
                     "closed": current_year.year_label if current_year else None,
                     "started": new_label,
                     "accounts_removed": removed,
                     "fees_carried": carried,
                 })
    await db.commit()
    await db.refresh(new_year)
    from app.core.cache import invalidate_academic_year
    await invalidate_academic_year(current_admin.school_id)

    # Notify this school's users only — the academic year is per-school, and a
    # bare `broadcast` would tell every other tenant to re-register too.
    await publish_to_school(
        db,
        school_id=current_admin.school_id,
        payload={
            "event": "new_academic_year",
            "year_label": new_label,
            "message": f"New academic year {new_label} has started. Please register again.",
        },
    )

    return {
        "id": new_year.id,
        "year_label": new_year.year_label,
        "is_current": new_year.is_current,
        "started_at": new_year.started_at.isoformat(),
    }


@router.post("/academic-years/init", response_model=dict, status_code=status.HTTP_201_CREATED)
async def init_academic_year(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Create the first academic year (only if none exists yet for this school)."""
    await _lock_school_years(db, current_admin.school_id)
    existing = await db.execute(
        select(AcademicYear).where(AcademicYear.school_id == current_admin.school_id)
    )
    if existing.scalars().first():
        raise HTTPException(status_code=409, detail="Academic year already exists.")

    now = datetime.now(timezone.utc)
    label = make_year_label(school_year_start(school_today()))
    year = AcademicYear(
        year_label=label,
        is_current=True,
        started_at=now,
        started_by_admin_id=current_admin.id,
        school_id=current_admin.school_id,
    )
    db.add(year)
    await db.commit()
    await db.refresh(year)
    return {
        "id": year.id,
        "year_label": year.year_label,
        "is_current": year.is_current,
        "started_at": year.started_at.isoformat(),
    }


# ─── Reports ──────────────────────────────────────────────────────────────────

@router.get("/reports/pending-fees")
async def download_pending_fees_report(
    academic_year: str = Query(..., max_length=20),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Generate and stream a grade-wise pending fees PDF report."""
    rows = await _fee_year_students(db, current_admin.school_id, academic_year)

    student_ids = [user.id for user, _ in rows]
    grades = {profile.grade for _, profile in rows}

    # Batch fetch: one query for all fee structures, one for all payments
    fs_result = await db.execute(
        select(FeeStructure).where(
            FeeStructure.academic_year == academic_year,
            FeeStructure.school_id == current_admin.school_id,
            FeeStructure.grade.in_(grades),
        )
    )
    fee_structures: dict[int, FeeStructure] = {fs.grade: fs for fs in fs_result.scalars().all()}

    payments_result = await db.execute(
        select(FeePayment)
        .where(FeePayment.student_id.in_(student_ids))
        .order_by(FeePayment.paid_at)
    )
    all_payments = payments_result.scalars().all()
    payments_by_student: dict[int, list] = {}
    for p in all_payments:
        payments_by_student.setdefault(p.student_id, []).append(p)

    summaries = []
    for user, profile in rows:
        fs = fee_structures.get(profile.grade)
        if fs:
            total_fee = float(fs.base_amount)
            for subj in (profile.additional_subjects or []):
                if subj == "economics":
                    total_fee += float(fs.economics_fee)
                elif subj == "computer":
                    total_fee += float(fs.computer_fee)
                elif subj == "ai":
                    total_fee += float(fs.ai_fee)
        else:
            total_fee = 0.0

        payments = payments_by_student.get(user.id, [])
        total_paid = round(sum(float(p.amount) for p in payments), 2)

        summaries.append({
            "student_id": user.id,
            "username": user.username,
            "grade": profile.grade,
            "total_fee": total_fee,
            "total_paid": total_paid,
            "balance_due": balance_due(total_fee, total_paid),
            "fee_set": fs is not None,
        })

    pdf_bytes = await pdf_service.generate_pending_fees_report(
        summaries, academic_year, school=await _report_school(db, current_admin.school_id))
    filename = f"pending_fees_{academic_year.replace('-', '_')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": attachment(filename)},
    )


@router.get("/reports/student-ledger/{student_id}")
async def download_student_ledger(
    student_id: int,
    academic_year: str = Query(..., max_length=20),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Generate and stream a fee ledger PDF for a specific student."""
    result = await db.execute(
        select(User, StudentProfile)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .where(User.id == student_id,
               User.school_id == current_admin.school_id,
               User.role == UserRole.student)
    )
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Student not found.")
    user, profile = row
    # A removed student is only listed under a past year (see
    # _fee_year_students); their ledger is that year's record.
    if user.deleted_at is not None and not any(
            u.id == user.id for u, _ in await _fee_year_students(
                db, current_admin.school_id, academic_year)):
        raise HTTPException(status_code=404, detail="Student not found.")

    fs_result = await db.execute(
        select(FeeStructure).where(
            FeeStructure.grade == profile.grade,
            FeeStructure.school_id == current_admin.school_id,
            FeeStructure.academic_year == academic_year,
        )
    )
    fs = fs_result.scalar_one_or_none()
    if fs:
        total_fee = float(fs.base_amount)
        for subj in (profile.additional_subjects or []):
            if subj == "economics":
                total_fee += float(fs.economics_fee)
            elif subj == "computer":
                total_fee += float(fs.computer_fee)
            elif subj == "ai":
                total_fee += float(fs.ai_fee)
    else:
        total_fee = 0.0

    payments_result = await db.execute(
        select(FeePayment).where(FeePayment.student_id == user.id).order_by(FeePayment.paid_at)
    )
    payments = payments_result.scalars().all()
    total_paid = round(sum(float(p.amount) for p in payments), 2)

    # Build fee breakdown
    fee_breakdown = []
    if fs:
        fee_breakdown.append({"label": "Base Tuition Fee", "amount": float(fs.base_amount)})
        for subj in (profile.additional_subjects or []):
            if subj == "economics":
                fee_breakdown.append({"label": "Economics (Additional)", "amount": float(fs.economics_fee)})
            elif subj == "computer":
                fee_breakdown.append({"label": "Computer Applications (Additional)", "amount": float(fs.computer_fee)})
            elif subj == "ai":
                fee_breakdown.append({"label": "Artificial Intelligence (Additional)", "amount": float(fs.ai_fee)})

    student_data = {
        "username": user.username,
        "grade": profile.grade,
        "total_fee": total_fee,
        "total_paid": total_paid,
        "balance_due": balance_due(total_fee, total_paid),
        "refund_due": refund_due(total_fee, total_paid, fee_set=fs is not None),
        "fee_set": fs is not None,
        "fee_breakdown": fee_breakdown,
        "payments": [
            {"id": p.id, "amount": float(p.amount), "paid_at": p.paid_at.isoformat(), "notes": p.notes}
            for p in payments
        ],
    }

    pdf_bytes = await pdf_service.generate_student_ledger_report(
        student_data, academic_year, school=await _report_school(db, current_admin.school_id))
    filename = f"ledger_{user.username}_{academic_year.replace('-', '_')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": attachment(filename)},
    )


async def _report_school(db: AsyncSession, school_id: int) -> dict:
    """The school's name and logo bytes for a report header (#28)."""
    return await school_branding(db, school_id)


async def _report_window(db: AsyncSession, school_id: int,
                         from_date: Optional[str], to_date: Optional[str]):
    """(start, end, label) — defaults to the current academic year so far."""
    end = parse_iso_date(to_date) if to_date else school_today()
    if from_date:
        start = parse_iso_date(from_date)
    else:
        year = (await db.execute(
            select(AcademicYear).where(AcademicYear.school_id == school_id,
                                       AcademicYear.is_current == True)
        )).scalar_one_or_none()
        # The school's calendar day the year started on, not the UTC one.
        start = school_today(year.started_at) if year else end.replace(day=1)
    if start > end:
        raise HTTPException(status_code=422, detail="The start date is after the end date.")
    label = f"{start.strftime('%d %b %Y')} – {end.strftime('%d %b %Y')}"
    return start, end, label


async def _year_start_moment(db: AsyncSession, school_id: int, from_date: Optional[str],
                             start: date) -> datetime:
    """When the report's students must still have been here. The current year's
    default starts at the moment the year began: Close Year removes last year's
    class at that moment, on the same calendar day."""
    if not from_date:
        started = (await db.execute(
            select(AcademicYear.started_at).where(AcademicYear.school_id == school_id,
                                                  AcademicYear.is_current == True)
        )).scalar_one_or_none()
        if started is not None:
            return started
    return school_day_start(start)


async def _grade_students(db: AsyncSession, school_id: int, grade: int,
                          start: date, end: date, here_from: datetime):
    """(id, username) of the grade's students during [start, end].

    It was the grade's current students only, so a report for a range in an
    earlier year listed this year's class with no records and left out last
    year's students, whose records they were (Close Year removes them). An
    account counts if it existed at some point in the range.
    """
    return [tuple(r) for r in (await db.execute(
        select(User.id, User.username)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .where(User.school_id == school_id,
               User.role == UserRole.student,
               _was_a_student(),
               StudentProfile.grade == grade,
               User.created_at < school_day_start(end + timedelta(days=1)),
               or_(User.deleted_at.is_(None),
                   User.deleted_at > here_from))
        .order_by(User.username)
    )).all()]


def _pdf_response(pdf_bytes: bytes, filename: str) -> Response:
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": attachment(filename)},
    )


@router.get("/reports/attendance")
async def download_attendance_report(
    grade: int = Query(..., ge=8, le=10),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Per-student attendance for a grade over a date range (#28)."""
    start, end, label = await _report_window(db, current_admin.school_id, from_date, to_date)
    students = await _grade_students(db, current_admin.school_id, grade, start, end,
                                     await _year_start_moment(db, current_admin.school_id, from_date, start))
    # The listed students' periods, whatever grade they were taken in: by
    # grade, a student moved from 8 to 9 had their Grade 8 periods in neither
    # report, though their own percentage counts them. Marks work the same way.
    ids = [sid for sid, _ in students]
    marks = (await db.execute(
        select(Attendance.student_id, Attendance.status)
        .where(Attendance.school_id == current_admin.school_id,
               Attendance.student_id.in_(ids),
               Attendance.date >= start, Attendance.date <= end,
               not_on_holiday(current_admin.school_id))
    )).all() if ids else []
    rows = attendance_rows(students, [(sid, st.value if hasattr(st, "value") else st)
                                      for sid, st in marks])
    pdf = await pdf_service.generate_attendance_report(
        rows, grade, label, school=await _report_school(db, current_admin.school_id),
        low_percent=LOW_ATTENDANCE_PERCENT)
    return _pdf_response(pdf, f"attendance_grade{grade}_{start}_{end}.pdf")


@router.get("/reports/marks")
async def download_marks_report(
    grade: int = Query(..., ge=8, le=10),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Marks per subject and overall for a grade over a date range (#28)."""
    start, end, label = await _report_window(db, current_admin.school_id, from_date, to_date)
    students = await _grade_students(db, current_admin.school_id, grade, start, end,
                                     await _year_start_moment(db, current_admin.school_id, from_date, start))
    ids = [sid for sid, _ in students]
    grades = (await db.execute(
        select(Grade.student_id, Grade.subject, Grade.marks_obtained, Grade.max_marks)
        .where(Grade.school_id == current_admin.school_id,
               Grade.student_id.in_(ids),
               # Bounded by school-time midnights: date(created_at) took the
               # UTC date, so marks entered 00:00-05:30 IST fell on the day
               # (and at a month end, the report) before.
               Grade.created_at >= school_day_start(start),
               Grade.created_at < school_day_start(end + timedelta(days=1)))
    )).all() if ids else []
    by_subject, overall = marks_rows(students, [tuple(g) for g in grades])
    pdf = await pdf_service.generate_marks_report(
        by_subject, overall, grade, label,
        school=await _report_school(db, current_admin.school_id))
    return _pdf_response(pdf, f"marks_grade{grade}_{start}_{end}.pdf")


# ─── Feedback (in-app problem reports) ────────────────────────────────────────

@router.get("/feedback", response_model=List[FeedbackResponse])
async def list_feedback(
    only_open: bool = Query(True, description="Hide resolved reports"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """List user-submitted problem reports, newest first."""
    from app.models.feedback import FeedbackReport

    stmt = (
        select(FeedbackReport)
        .where(FeedbackReport.school_id == current_admin.school_id)
        .order_by(FeedbackReport.created_at.desc(), FeedbackReport.id.desc())
    )
    if only_open:
        stmt = stmt.where(FeedbackReport.resolved == False)
    stmt = stmt.offset(skip).limit(limit)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.patch("/feedback/{report_id}/resolve", status_code=status.HTTP_204_NO_CONTENT)
async def resolve_feedback(
    report_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Mark a feedback report as resolved."""
    from app.models.feedback import FeedbackReport

    result = await db.execute(
        select(FeedbackReport).where(
            FeedbackReport.id == report_id,
            FeedbackReport.school_id == current_admin.school_id,
        )
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Feedback report not found.")
    if report.resolved:
        return
    report.resolved = True
    report.resolved_at = datetime.now(timezone.utc)
    await _audit(db, current_admin.id, "resolve_feedback", "feedback_report", report.id, None)
    await db.commit()


# ─── Broadcasts ───────────────────────────────────────────────────────────────

@router.get("/broadcasts")
async def admin_list_broadcasts(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
    # Newest first, a page at a time: the whole history (every year) was sent
    # on each open — 16 MB for 15,000 broadcasts (load test 2026-12-12).
    skip: int = Query(0, ge=0, le=1_000_000),
    limit: int = Query(BROADCAST_PAGE_SIZE, ge=1, le=BROADCAST_PAGE_SIZE),
):
    """Every broadcast in the school, newest first, with its sender."""
    from app.models.homework import Broadcast
    from app.schemas.homework import BroadcastResponse
    rows = (await db.execute(
        select(Broadcast, User.username)
        .join(User, User.id == Broadcast.sender_id)
        .where(Broadcast.school_id == current_admin.school_id)
        .order_by(Broadcast.created_at.desc(), Broadcast.id.desc())
        .offset(skip).limit(limit)
    )).all()
    return [
        BroadcastResponse(
            id=b.id, sender_id=b.sender_id, sender_username=name,
            title=b.title, message=b.message, target_type=b.target_type,
            target_grade=b.target_grade, created_at=b.created_at,
        )
        for b, name in rows
    ]


@router.delete("/broadcasts/{broadcast_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_broadcast(
    broadcast_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Delete any broadcast in the school (e.g. one from a teacher who left)."""
    from app.services.broadcast_service import delete_broadcast
    await delete_broadcast(db, broadcast_id, current_admin)
    await _audit(db, current_admin.id, "delete_broadcast", "broadcast", broadcast_id)
    await db.commit()
