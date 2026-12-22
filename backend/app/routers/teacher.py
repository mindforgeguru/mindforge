"""
Teacher router — all endpoints require teacher role.
"""

import asyncio
import hashlib
import logging
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, delete, func, literal_column, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.cpu_pool import run_cpu
from app.core.downloads import attachment
from app.core.paper_marks import paper_total
from app.core.paper_choices import SPARES, paper_choices
from app.core.paper_shuffle import mark_option_order, shuffle_paper
from app.core.paper_files import paper_file_base
from app.services.school_branding import school_board, school_branding
from app.core.mcq_key import clean_edited_mcq
from app.core.attempt_policy import is_missed
from app.core.optional_subjects import optional_code_for, takes_subject, takes_subject_clause
from app.core.test_publishing import empty_paper_error
from app.core.timetable_alerts import timetable_alert
from app.core.text_clean import clean_text
from app.core.question_shape import OFFLINE_ONLY_TYPES, clean_edited_question
from app.core.absence_alerts import (
    newly_absent, no_longer_absent, parent_absence_body, parent_correction_body,
    student_correction_body,
)
from app.core.push_recipients import can_receive_push
from app.core.test_ownership import decide_test_change
from app.core.config import settings
from app.core.database import get_db
from app.core.mask_utils import mask_phone, mask_email
from app.core.redis_client import redis_manager
from app.core.academic_year import since, year_started_at
from app.core.school_time import parse_iso_date, school_day_start, school_today
from app.core.holiday_attendance import is_holiday, not_on_holiday, sync_attendance_xp
from app.core.homework_review import locked_absent, review_day, reviewable
from app.core.chapter_match import chapter_contains, exact_chapter
from app.core.grade_guard import require_grade_offered
from app.core.security import get_current_teacher
from app.core.school_subjects import listed_name, require_subject, stored_subjects
from app.core.ai_files import MAX_TEST_PAGES, fit_test_sources, page_count, too_long_message
from app.core.upload_utils import PdfTooLong, reject_if_oversize, validate_and_strip_exif, validate_document
from app.models.attendance import Attendance, AttendanceStatus
from app.models.grade import Grade, GradeType
from app.models.test import Test, TestSubmission, TestType
from app.models.timetable import TimetableConfig, TimetableSlot
from app.models.user import User, StudentProfile, TeacherProfile, UserRole
from app.schemas.attendance import AttendanceBulkCreate, AttendanceResponse
from app.schemas.grade import GradeCreate, GradeResponse
from app.schemas.test import OfflineGradesBulk, TestGenerationParams, TestQuestionsUpdate, TestResponse
from app.schemas.timetable import TimetableConfigResponse, TimetablePeriodClear, TimetableSlotCreate, TimetableSlotResponse
from app.schemas.user import AdminMpinUpdate, BioUpdate, UserResponse, TeacherWithSubjectsResponse
from app.schemas.homework import (
    HomeworkCreate,
    NoHomeworkCreate,
    HomeworkResponse,
    HomeworkCompletionBulkUpdate,
    HomeworkCompletionDetail,
    HomeworkCompletionsResponse,
    BroadcastCreate,
    BroadcastResponse,
)
from app.models.homework import Homework, HomeworkCompletion, HomeworkType, Broadcast
from app.models.xp import XPReason
from app.services import ai_service, notification_service, pdf_service, storage_service, xp_service
from app.core.quiz_window import start_window_on_first_publish
from app.core.test_timing import (
    online_time_limit_minutes,
    auto_quiz_time_limit_minutes,
)
from app.core.mpin_guard import mpin_matches
from app.services.broadcast_service import BROADCAST_PAGE_SIZE
from app.services.realtime_service import (
    announce_test_to_students, publish_to_grade, publish_to_school, publish_to_users,
)


# Test generation limits. Per type stays above the total, so a form from an
# older app gets the total's plain message, not a raw validation error.
MAX_PER_TYPE = 50
# 40 (user decision 2026-12-18; was 100): real papers of 100 and 60
# both ran out of time and were lost. The app's form stops at the same number.
MAX_QUESTIONS_PER_TEST = 40
# A little over the AI call's own limit (285 s): how long "this test is being
# made" outlives a server that stopped midway.
_GENERATION_MAX_SECONDS = 330



def _content_key(*parts) -> str:
    """Stable short key for 'the same request again' (double tap / retry)."""
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:32]

router = APIRouter()
logger = logging.getLogger(__name__)


async def _require_test_owner(test: Test, teacher: User, db: AsyncSession) -> None:
    # Defend against cross-teacher IDOR on owned-test endpoints. Every caller
    # loads the test scoped to the teacher's school, so another school's test
    # is already a 404 before this runs. Within the school the /tests listing
    # is intentionally school-wide — the teacher can already see this test
    # exists — so a refusal says why (403) rather than pretending it doesn't
    # (#40: the app showed "Save failed: Test not found"). Operating on a
    # specific test (read details, modify, delete,
    # download artifacts, post grades, publish) is for its creator —
    # unless the creator has left. A removed teacher's tests used to be
    # stranded: nobody could unpublish them, mark them or see submissions,
    # and the admin has no test screens. A colleague in the same school may
    # look after those.
    is_creator = test.teacher_id == teacher.id
    decision = decide_test_change(
        is_creator=is_creator,
        same_school=test.school_id == teacher.school_id,
        creator_active=is_creator or await _creator_is_active(test, db),
    )
    if decision == "not_found":
        raise HTTPException(status_code=404, detail="Test not found")
    if decision == "forbidden":
        raise HTTPException(
            status_code=403,
            detail="Only the teacher who created this test can change it.",
        )


async def _creator_is_active(test: Test, db: AsyncSession) -> bool:
    if test.teacher_id is None:
        return False
    return (await db.execute(
        select(User.id).where(
            User.id == test.teacher_id,
            User.deleted_at.is_(None),
            User.is_active == True,  # noqa: E712
        )
    )).scalar_one_or_none() is not None


# ─── Teacher Profile ───────────────────────────────────────────────────────────

@router.get("/profile", response_model=UserResponse)
async def get_teacher_profile(
    current_teacher: User = Depends(get_current_teacher),
):
    """Return the current teacher's profile."""
    return current_teacher


@router.get("/profile/bio")
async def get_teacher_bio(
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Return the teacher's current bio."""
    result = await db.execute(
        select(TeacherProfile).where(TeacherProfile.user_id == current_teacher.id)
    )
    profile = result.scalar_one_or_none()
    return {"bio": profile.bio if profile else None}


@router.put("/profile/bio")
async def update_teacher_bio(
    payload: BioUpdate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Update the teacher's bio (max 500 chars)."""
    bio = payload.bio or ""
    result = await db.execute(
        select(TeacherProfile).where(TeacherProfile.user_id == current_teacher.id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Teacher profile not found.")
    profile.bio = bio or None
    await db.commit()
    return {"bio": profile.bio}


@router.post("/profile/photo", status_code=status.HTTP_200_OK)
async def upload_teacher_photo(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Upload or replace the teacher's profile picture."""
    reject_if_oversize(file)
    raw = await file.read()
    file_bytes, ext = await run_cpu(validate_and_strip_exif, raw, file.filename or "upload")
    bucket = "mindforge-profiles"
    key = storage_service.profile_object_key(f"profiles/teacher/{current_teacher.id}", ext)
    await storage_service.upload_file(bucket, key, file_bytes)
    public_url = storage_service.get_public_url(bucket, key)

    result = await db.execute(select(User).where(User.id == current_teacher.id))
    teacher_user = result.scalar_one()
    old_url = teacher_user.profile_pic_url
    teacher_user.profile_pic_url = public_url
    await db.commit()
    await storage_service.delete_by_media_url(old_url)
    return {"profile_pic_url": public_url}


@router.put("/profile/mpin", status_code=status.HTTP_200_OK)
async def change_teacher_mpin(
    payload: AdminMpinUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Change the teacher's MPIN after verifying the current one."""
    from app.core.security import (
        hash_mpin_async, issue_session, revoke_all_sessions,
    )
    if not await mpin_matches(current_teacher, payload.current_mpin, request):
        raise HTTPException(status_code=400, detail="Current MPIN is incorrect.")
    result = await db.execute(select(User).where(User.id == current_teacher.id))
    teacher_user = result.scalar_one()
    teacher_user.mpin_hash = await hash_mpin_async(payload.new_mpin)
    # End every session, including this one, then hand the caller a new pair —
    # changing a suspected-leaked MPIN has to kick whoever else holds a token.
    revoke_all_sessions(teacher_user)
    await db.commit()
    return {"message": "MPIN updated successfully.", **issue_session(teacher_user)}


# ─── Students ──────────────────────────────────────────────────────────────────

async def _period_subject(db: AsyncSession, school_id: int, grade: int,
                          day: date, period: int) -> Optional[str]:
    """The subject timetabled for this grade's period on `day`, if any."""
    return (await db.execute(
        select(TimetableSlot.subject).where(
            TimetableSlot.school_id == school_id,
            TimetableSlot.grade == grade,
            TimetableSlot.slot_date == day,
            TimetableSlot.period_number == period,
            TimetableSlot.is_holiday == False,  # noqa: E712
        )
    )).scalar_one_or_none()


@router.get("/students", response_model=List[UserResponse])
async def get_students_in_grade(
    grade: int = Query(...),
    subject: Optional[str] = Query(None, max_length=100),
    date: Optional[str] = Query(None, description="With period: list who takes that period's subject."),
    period: Optional[int] = Query(None, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Return all active, approved students enrolled in a specific grade.
    Phone and email are partially masked — teachers see enough to contact a
    family but not the full PII that only admins should hold.

    With `subject`, only students who take it: an optional-subject paper's
    marks sheet listed the whole grade (QA 2026-12-16).
    """
    query = (
        select(User)
        .join(StudentProfile, User.id == StudentProfile.user_id)
        .where(
            StudentProfile.grade == grade,
            StudentProfile.school_id == current_teacher.school_id,
            User.is_active == True,
            User.is_approved == True,
        )
        .order_by(func.lower(User.username), User.username)
    )
    # An optional-subject period's attendance lists only the students who
    # take it; the rest get no mark for that period (user decision 2026-12-16).
    if subject is None and date is not None and period is not None:
        subject = await _period_subject(
            db, current_teacher.school_id, grade, parse_iso_date(date), period)
    clause = takes_subject_clause(StudentProfile.additional_subjects, subject)
    if clause is not None:
        query = query.where(clause)
    result = await db.execute(query)
    students = result.scalars().all()
    return [
        UserResponse(
            id=s.id,
            username=s.username,
            role=s.role,
            is_active=s.is_active,
            is_approved=s.is_approved,
            created_at=s.created_at,
            deleted_at=s.deleted_at,
            profile_pic_url=s.profile_pic_url,
            phone=mask_phone(s.phone),
            email=mask_email(s.email),
        )
        for s in students
    ]


# ─── Attendance ────────────────────────────────────────────────────────────────

@router.get("/attendance/dates", response_model=List[str])
async def get_attendance_dates(
    grade: int = Query(...),
    month: str = Query(..., description="YYYY-MM"),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Return distinct dates (YYYY-MM-DD) that have attendance records for grade in a given month."""
    from datetime import date as dt_date
    try:
        year, mon = (int(part) for part in month.split("-"))
        first_day = dt_date(year, mon, 1)
    except ValueError:
        raise HTTPException(status_code=422, detail="month must be YYYY-MM.")
    import calendar as cal_mod
    last_day = dt_date(year, mon, cal_mod.monthrange(year, mon)[1])
    result = await db.execute(
        select(func.distinct(Attendance.date))
        .where(Attendance.grade == grade)
        .where(Attendance.school_id == current_teacher.school_id)
        .where(Attendance.date >= first_day)
        .where(Attendance.date <= last_day)
        .order_by(Attendance.date)
    )
    return [str(row) for row in result.scalars().all()]


@router.get("/attendance", response_model=List[AttendanceResponse])
async def get_attendance(
    grade: int = Query(..., description="Class grade (8, 9, or 10)"),
    date: Optional[str] = Query(None, description="Filter by date YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Retrieve attendance records for a grade, optionally filtered by date.

    Dedupes by (student_id, date, period) — past races can leave more
    than one row per slot. The latest row (highest id) wins; older
    duplicates are dropped from the response so the UI reflects a
    single canonical status per student per period.
    """
    query = select(Attendance).where(
        Attendance.grade == grade,
        Attendance.school_id == current_teacher.school_id,
    )
    if date:
        parsed_date = parse_iso_date(date)
        query = query.where(Attendance.date == parsed_date)
    result = await db.execute(query.order_by(Attendance.date.desc(), Attendance.period, Attendance.id))
    rows = result.scalars().all()
    # Keep the most recent row per (student, date, period) slot.
    canonical: dict[tuple[int, date, int], Attendance] = {}
    for r in rows:
        canonical[(r.student_id, r.date, r.period)] = r
    return list(canonical.values())


@router.post("/attendance", response_model=List[AttendanceResponse], status_code=status.HTTP_201_CREATED)
async def mark_attendance(
    payload: AttendanceBulkCreate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    """
    Bulk-mark attendance for a class period.
    Clients should include X-Idempotency-Key (UUID) to prevent duplicate submissions
    if a request is retried after a timeout.
    Emits a WebSocket event to all students in the grade after saving.
    """
    # The school's day has `periods_per_day` periods (8 until the admin sets
    # it, as in the app); a later period does not exist — it was accepted, and
    # earned the student XP.
    from app.core.cache import get_timetable_config_cached
    config = await get_timetable_config_cached(db, current_teacher.school_id)
    per_day = config.periods_per_day if config else 8
    if payload.period > per_day:
        raise HTTPException(status_code=422, detail=f"The school day has {per_day} periods.")

    # A declared holiday has no classes; marks on it counted toward every
    # student's percentage and XP. A day with no timetable at all is not a
    # holiday, and neither is one where any period is taught.
    if await is_holiday(db, current_teacher.school_id, payload.grade, payload.date):
        raise HTTPException(
            status_code=409,
            detail=(f"{payload.date} is marked as a holiday for Grade {payload.grade}. "
                    f"To hold classes that day, add its periods in the timetable first."),
        )

    student_ids = [item.student_id for item in payload.records]

    # Every student marked must be a live student of this school in this grade.
    # Without the school check a teacher could create attendance on another
    # school's students; without the grade and account checks, file a grade-10
    # student (and their XP) under a grade-8 period, or mark a removed one.
    if student_ids:
        valid_result = await db.execute(
            select(StudentProfile.user_id)
            .join(User, User.id == StudentProfile.user_id)
            .where(
                StudentProfile.user_id.in_(student_ids),
                StudentProfile.school_id == current_teacher.school_id,
                StudentProfile.grade == payload.grade,
                User.deleted_at.is_(None),
                User.is_active == True,  # noqa: E712
                # A pending sign-up can be rejected, which deletes it and
                # (ON DELETE CASCADE) its attendance with it (2026-12-18).
                User.is_approved == True,  # noqa: E712
            )
        )
        valid_ids = {row[0] for row in valid_result.all()}
        if set(student_ids) - valid_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more students were not found.",
            )
        # An optional-subject period is marked only for the students who take
        # it: the rest were marked absent for a class they don't attend
        # (user decision 2026-12-16).
        period_subject = await _period_subject(
            db, current_teacher.school_id, payload.grade, payload.date, payload.period)
        clause = takes_subject_clause(StudentProfile.additional_subjects, period_subject)
        if clause is not None:
            takers = {row[0] for row in (await db.execute(
                select(StudentProfile.user_id).where(
                    StudentProfile.user_id.in_(student_ids), clause)
            )).all()}
            if set(student_ids) - takers:
                raise HTTPException(status_code=422, detail=(
                    f"Period {payload.period} is {period_subject}: mark only the "
                    f"students who take it."))

    # Batch-fetch all existing records for this date/period in one query.
    # There may be duplicates per (student, date, period) from past races
    # — we update the oldest one and delete the rest so the slot is
    # canonical going forward.
    existing_result = await db.execute(
        select(Attendance).where(
            Attendance.student_id.in_(student_ids),
            Attendance.date == payload.date,
            Attendance.period == payload.period,
        ).order_by(Attendance.id)
    )
    existing_by_student: dict[int, list[Attendance]] = {}
    for att in existing_result.scalars().all():
        existing_by_student.setdefault(att.student_id, []).append(att)
    # Read before the loop below overwrites the statuses.
    already_absent = {
        sid for sid, atts in existing_by_student.items()
        if atts[0].status == AttendanceStatus.absent
    }

    records = []
    for item in payload.records:
        duplicates = existing_by_student.get(item.student_id, [])
        if duplicates:
            primary = duplicates[0]
            primary.status = item.status
            primary.teacher_id = current_teacher.id
            for dup in duplicates[1:]:
                await db.delete(dup)
            records.append(primary)
        else:
            att = Attendance(
                student_id=item.student_id,
                teacher_id=current_teacher.id,
                grade=payload.grade,
                period=payload.period,
                date=payload.date,
                status=item.status,
                school_id=current_teacher.school_id,
            )
            db.add(att)
            records.append(att)

    # Claimed here, after every check and just before the save: claimed at
    # the top, a refused request (an overpayment, a period the day doesn't
    # have) used the key up, and the corrected retry with the same key was
    # told "already recorded" though nothing was saved (2026-12-17).
    idem_key = f"attend:{current_teacher.id}:{x_idempotency_key}" if x_idempotency_key else None
    if idem_key and not await redis_manager.consume_idempotency_key(idem_key):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate request: this attendance submission was already processed.",
        )
    try:
        await db.commit()
    except Exception:
        if idem_key:
            await redis_manager.release_idempotency_key(idem_key)
        raise
    for r in records:
        await db.refresh(r)

    # Award attendance XP to every student marked present. Reference key is
    # "<date>:<period>" so a student earns this exactly once per period
    # even if the teacher resubmits attendance.
    attendance_ref = f"{payload.date.isoformat()}:{payload.period}"
    for item in payload.records:
        if item.status != AttendanceStatus.present:
            # A correction from present takes the award back.
            await xp_service.revoke_xp(
                db, student_id=item.student_id, reasons=[XPReason.ATTENDANCE],
                reference_id=attendance_ref,
            )
            continue
        await xp_service.award_xp(
            db,
            student_id=item.student_id,
            reason=XPReason.ATTENDANCE,
            amount=xp_service.ATTENDANCE_XP,
            reference_id=attendance_ref,
            description=(
                f"Present on {payload.date.isoformat()} "
                f"(Period {payload.period})"
            ),
        )

    # Broadcast attendance update to all students in the grade (+ staff, whose
    # dashboards show today's attendance workflow state).
    await publish_to_grade(
        db,
        school_id=current_teacher.school_id,
        grade=payload.grade,
        include_staff=True,
        payload={
            "event": "attendance_updated",
            "date": str(payload.date),
            "period": payload.period,
            "grade": payload.grade,
        },
    )

    # ── Push notifications: newly absent, and absences corrected to present ──
    absent_ids = newly_absent(
        (item.student_id for item in payload.records
         if item.status == AttendanceStatus.absent),
        already_absent,
    )
    corrected_ids = no_longer_absent(
        (item.student_id for item in payload.records
         if item.status != AttendanceStatus.absent),
        already_absent,
    )
    if absent_ids or corrected_ids:
        await _push_attendance_alerts(
            db, str(payload.date), str(payload.period), absent_ids, corrected_ids)

    return records


async def _push_attendance_alerts(db: AsyncSession, date_str: str, period_str: str,
                                  absent_ids: list[int], corrected_ids: list[int]) -> None:
    """Push "absent" to students this save made absent, and a correction to
    those it moved back to present — each to the student and their parent."""
    ids = list(absent_ids) + list(corrected_ids)
    profiles = (await db.execute(
        select(StudentProfile).where(StudentProfile.user_id.in_(ids))
    )).scalars().all()
    all_user_ids = set(ids) | {p.parent_user_id for p in profiles if p.parent_user_id}
    token_map = {row.id: row.fcm_token for row in await db.execute(
        select(User.id, User.fcm_token)
        .where(User.id.in_(all_user_ids), can_receive_push())
    )}
    names = {row.id: row.username for row in await db.execute(
        select(User.id, User.username).where(User.id.in_(ids)))}
    absent = set(absent_ids)

    for profile in profiles:
        if profile.user_id in absent:
            title = "Attendance Alert"
            student_body = f"You were marked absent on {date_str} (Period {period_str})."
            parent_body = parent_absence_body(
                names.get(profile.user_id), date_str, period_str)
        else:
            title = "Attendance Corrected"
            student_body = student_correction_body(date_str, period_str)
            parent_body = parent_correction_body(
                names.get(profile.user_id), date_str, period_str)
        student_token = token_map.get(profile.user_id)
        if student_token:
            notification_service.spawn(notification_service.send_to_token(
                token=student_token, title=title, body=student_body,
                data={"route": "/student/attendance"},
            ))
        parent_token = token_map.get(profile.parent_user_id) if profile.parent_user_id else None
        if parent_token:
            notification_service.spawn(notification_service.send_to_token(
                token=parent_token, title=title, body=parent_body,
                data={"route": "/parent/attendance"},
            ))


# ─── Timetable ─────────────────────────────────────────────────────────────────

@router.get("/teachers", response_model=List[TeacherWithSubjectsResponse])
async def get_all_teachers(
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Get list of all active, approved teachers with their teachable subjects."""
    from sqlalchemy.orm import selectinload
    result = await db.execute(
        select(User)
        .options(selectinload(User.teacher_profile))
        .where(
            User.role == "teacher",
            User.school_id == current_teacher.school_id,
            User.is_active == True,
            User.is_approved == True,
        )
        .order_by(func.lower(User.username), User.username)
    )
    teachers = result.scalars().all()
    return [
        TeacherWithSubjectsResponse(
            id=t.id,
            username=t.username,
            role=t.role,
            is_active=t.is_active,
            is_approved=t.is_approved,
            created_at=t.created_at,
            deleted_at=t.deleted_at,
            profile_pic_url=t.profile_pic_url,
            teachable_subjects=t.teacher_profile.teachable_subjects if t.teacher_profile else [],
        )
        for t in teachers
    ]


@router.get("/timetable-config", response_model=Optional[TimetableConfigResponse])
async def get_timetable_config(
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Return the timetable config (period count + times) created by admin."""
    result = await db.execute(
        select(TimetableConfig).where(
            TimetableConfig.school_id == current_teacher.school_id
        )
    )
    return result.scalar_one_or_none()


@router.get("/my-timetable", response_model=List[TimetableSlotResponse])
async def get_my_timetable(
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Every slot assigned to the current teacher this year, past and upcoming:
    the calendar marks days with classes and lets the teacher browse back.
    Close Year clears the timetable, so this stays bounded to one year."""
    result = await db.execute(
        select(TimetableSlot)
        .where(
            TimetableSlot.teacher_id == current_teacher.id,
        )
        .order_by(TimetableSlot.slot_date, TimetableSlot.period_number)
    )
    return result.scalars().all()


@router.get("/timetable", response_model=List[TimetableSlotResponse])
async def get_timetable(
    grade: int = Query(...),
    date: str = Query(...),  # YYYY-MM-DD
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Get timetable for a grade on a specific date."""
    from sqlalchemy.orm import aliased
    from app.core.slot_teacher import slot_teacher_join
    slot_date = parse_iso_date(date)
    TeacherUser = aliased(User, name="teacher")
    rows = (await db.execute(
        select(TimetableSlot, TeacherUser.username)
        .outerjoin(TeacherUser, slot_teacher_join(TimetableSlot, TeacherUser, school_today()))
        .where(TimetableSlot.grade == grade,
               TimetableSlot.school_id == current_teacher.school_id,
               TimetableSlot.slot_date == slot_date)
        .order_by(TimetableSlot.period_number)
    )).all()
    # teacher_id is kept as stored: the editor checks it against the
    # current teacher list itself.
    return [
        TimetableSlotResponse.model_validate(slot).model_copy(
            update={"teacher_username": username})
        for slot, username in rows
    ]


@router.post("/timetable/delete", status_code=status.HTTP_200_OK)
async def delete_timetable_for_grade_date(
    grade: int = Query(...),
    date: str = Query(...),  # YYYY-MM-DD
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Delete all timetable slots for a given grade and date."""
    from sqlalchemy import delete as sql_delete
    slot_date = parse_iso_date(date)
    was_holiday = await is_holiday(db, current_teacher.school_id, grade, slot_date)
    result = await db.execute(
        sql_delete(TimetableSlot).where(
            TimetableSlot.grade == grade,
            TimetableSlot.school_id == current_teacher.school_id,
            TimetableSlot.slot_date == slot_date,
        )
    )
    await db.commit()
    deleted = result.rowcount
    await sync_attendance_xp(db, current_teacher.school_id, grade, slot_date, was=was_holiday)
    if deleted:
        # Saving a slot is announced; so is taking the day away.
        await publish_to_grade(
            db,
            school_id=current_teacher.school_id,
            grade=grade,
            include_staff=True,
            payload={
                "event": "timetable_updated",
                "grade": grade,
                "slot_date": date,
                "deleted": True,
            },
        )
    return {"deleted": deleted, "message": f"Deleted {deleted} slot(s) for Grade {grade} on {date}."}


def _slot_still(expected):
    """SQL: the period is still as the editor loaded it."""
    return and_(
        func.coalesce(TimetableSlot.subject, "") == (expected.subject or ""),
        TimetableSlot.teacher_id.is_not_distinct_from(expected.teacher_id),
        TimetableSlot.is_holiday == expected.is_holiday,
        func.coalesce(TimetableSlot.comment, "") == (expected.comment or ""),
    )


async def _slot_changed(db: AsyncSession, school_id: int, payload) -> HTTPException:
    """The 409 for a period someone else changed, with what it holds now."""
    current = (await db.execute(
        select(TimetableSlot).where(
            TimetableSlot.school_id == school_id,
            TimetableSlot.grade == payload.grade,
            TimetableSlot.slot_date == payload.slot_date,
            TimetableSlot.period_number == payload.period_number,
        )
    )).scalar_one_or_none()
    return HTTPException(
        status_code=409,
        detail={
            "code": "timetable_slot_changed",
            "message": (
                f"Period {payload.period_number} was changed by someone "
                f"else while you were editing."
            ),
            "current": (
                TimetableSlotResponse.model_validate(current).model_dump(mode="json")
                if current else None
            ),
        },
    )


@router.post("/timetable/clear-period", status_code=status.HTTP_200_OK)
async def clear_timetable_period(
    payload: TimetablePeriodClear,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Take one period off a day. The editor had no way to: a period set back
    to None was skipped, and the app still said "Timetable saved" (QA
    2026-12-19). A period someone else changed meanwhile is kept (409)."""
    was_holiday = await is_holiday(
        db, current_teacher.school_id, payload.grade, payload.slot_date)
    removed = (await db.execute(
        delete(TimetableSlot).where(
            TimetableSlot.school_id == current_teacher.school_id,
            TimetableSlot.grade == payload.grade,
            TimetableSlot.slot_date == payload.slot_date,
            TimetableSlot.period_number == payload.period_number,
            _slot_still(payload.expected),
        )
    )).rowcount
    if not removed:
        changed = await _slot_changed(db, current_teacher.school_id, payload)
        if changed.detail["current"] is None:
            return {"cleared": False}  # already gone, which is what was asked
        raise changed
    await db.commit()
    await sync_attendance_xp(
        db, current_teacher.school_id, payload.grade, payload.slot_date, was=was_holiday)
    await publish_to_grade(
        db,
        school_id=current_teacher.school_id,
        grade=payload.grade,
        include_staff=True,
        payload={
            "event": "timetable_updated",
            "grade": payload.grade,
            "slot_date": str(payload.slot_date),
            "deleted": True,
        },
    )
    return {"cleared": True}


@router.post("/timetable", response_model=TimetableSlotResponse, status_code=status.HTTP_200_OK)
async def create_timetable_slot(
    payload: TimetableSlotCreate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Upsert a timetable slot — updates if one exists for the same grade/date/period."""
    # `teacher_id` is client-supplied and goes straight onto the row, so it must
    # be confirmed to belong to this school. Without this a teacher could label
    # a slot with an arbitrary teacher_id — including one from another school.
    # The row's school_id is server-set, so this is an assignment-integrity
    # guard, not a data-leak fix, but a slot should never reference a foreign
    # teacher.
    if payload.teacher_id is not None:
        owner = (await db.execute(
            select(User.id).where(
                User.id == payload.teacher_id,
                User.school_id == current_teacher.school_id,
                User.role == UserRole.teacher,
                User.deleted_at.is_(None),
            )
        )).scalar_one_or_none()
        if owner is None:
            raise HTTPException(
                status_code=422,
                detail="teacher_id does not match a teacher in your school.",
            )

    # Rules the editor's pickers follow but the API didn't: the slot was saved
    # for a grade the school doesn't teach, past the day's last period, ending
    # before it started, or with a teacher already in another class then.
    await require_grade_offered(db, current_teacher.school_id, payload.grade)
    from app.core.cache import get_timetable_config_cached
    config = await get_timetable_config_cached(db, current_teacher.school_id)
    per_day = config.periods_per_day if config else 8
    if payload.period_number > per_day:
        raise HTTPException(status_code=422, detail=f"The school day has {per_day} periods.")
    if payload.start_time and payload.end_time and payload.end_time <= payload.start_time:
        raise HTTPException(status_code=422, detail="The period ends before it starts.")
    from app.core.school_week import refuse_sunday, sunday_classes
    if payload.slot_date.isoweekday() == 7:
        already_there = (await db.execute(
            select(TimetableSlot.id).where(
                TimetableSlot.school_id == current_teacher.school_id,
                TimetableSlot.grade == payload.grade,
                TimetableSlot.slot_date == payload.slot_date,
                TimetableSlot.period_number == payload.period_number,
                TimetableSlot.is_holiday == False,  # noqa: E712
            ).limit(1)
        )).scalar_one_or_none() is not None
        reason = refuse_sunday(payload.slot_date, sunday_on=sunday_classes(config),
                               is_holiday=payload.is_holiday, already_there=already_there)
        if reason:
            raise HTTPException(status_code=422, detail=reason)
    if payload.teacher_id is not None and not payload.is_holiday:
        # Two saves putting one teacher in two grades for the same period, sent
        # at once, each looked before the other wrote and both were stored.
        # Saves for this teacher, day and period now queue here until the
        # first commits, so the second sees it. (An advisory lock, not a unique
        # index: existing double-bookings would stop the migration.)
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
            {"k": f"timetable-teacher:{payload.teacher_id}:"
                  f"{payload.slot_date.isoformat()}:{payload.period_number}"},
        )
        clash_grade = (await db.execute(
            select(TimetableSlot.grade).where(
                TimetableSlot.school_id == current_teacher.school_id,
                TimetableSlot.slot_date == payload.slot_date,
                TimetableSlot.period_number == payload.period_number,
                TimetableSlot.teacher_id == payload.teacher_id,
                TimetableSlot.grade != payload.grade,
                # The other class has that day off.
                TimetableSlot.is_holiday == False,  # noqa: E712
            ).limit(1)
        )).scalar_one_or_none()
        if clash_grade is not None:
            raise HTTPException(
                status_code=409,
                detail=(f"That teacher already has Grade {clash_grade} in period "
                        f"{payload.period_number} that day."),
            )

    # One statement, so two saves of the same period at once cannot both insert
    # (uq_timetable_slot_period, migration 039). `xmax = 0` is true only for a
    # row this statement inserted.
    #
    # With `expected`, the write only lands if the period still looks the way
    # the editor loaded it — checked inside the same statement, so two teachers
    # saving the same period at once can't both pass. The loser gets 409 and
    # the current slot instead of being silently overwritten (J-21 / #39).
    if payload.subject and not payload.is_holiday:
        listed = listed_name(await stored_subjects(db, current_teacher.school_id),
                             payload.subject, payload.grade)
        if listed is not None:
            payload.subject = listed
        elif (await db.execute(
            # The editor re-sends the whole day: a period already saved in a
            # subject the admin has since removed may stay as it is.
            select(TimetableSlot.subject).where(
                TimetableSlot.school_id == current_teacher.school_id,
                TimetableSlot.grade == payload.grade,
                TimetableSlot.slot_date == payload.slot_date,
                TimetableSlot.period_number == payload.period_number,
            )
        )).scalar_one_or_none() != payload.subject:
            await require_subject(
                db, current_teacher.school_id, payload.grade, payload.subject)
    was_holiday = await is_holiday(
        db, current_teacher.school_id, payload.grade, payload.slot_date)
    fields = payload.model_dump(exclude={"expected"})
    expected = payload.expected
    stmt = pg_insert(TimetableSlot).values(**fields, school_id=current_teacher.school_id)
    conflict_target = ["school_id", "grade", "slot_date", "period_number"]
    if expected is not None and not expected.exists:
        stmt = stmt.on_conflict_do_nothing(index_elements=conflict_target)
    else:
        unchanged = None
        if expected is not None:
            unchanged = _slot_still(expected)
        stmt = stmt.on_conflict_do_update(
            index_elements=conflict_target,
            set_={k: stmt.excluded[k] for k in fields},
            where=unchanged,
        )
    stmt = stmt.returning(TimetableSlot.id, literal_column("xmax = 0").label("inserted"))
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        # Nothing was written; hand back what's there now.
        raise await _slot_changed(db, current_teacher.school_id, payload)
    is_new_slot = bool(row.inserted)
    if not payload.is_holiday:
        # A holiday is a marker in period 1. Teaching another period that day
        # left the marker, so the day showed both.
        await db.execute(delete(TimetableSlot).where(
            TimetableSlot.school_id == current_teacher.school_id,
            TimetableSlot.grade == payload.grade,
            TimetableSlot.slot_date == payload.slot_date,
            TimetableSlot.period_number != payload.period_number,
            TimetableSlot.is_holiday == True,  # noqa: E712
        ))
    await db.commit()
    await sync_attendance_xp(
        db, current_teacher.school_id, payload.grade, payload.slot_date, was=was_holiday)
    slot = await db.get(TimetableSlot, row.id, populate_existing=True)

    await publish_to_grade(
        db,
        school_id=current_teacher.school_id,
        grade=payload.grade,
        include_staff=True,
        payload={
            "event": "timetable_updated",
            "grade": payload.grade,
            "slot_date": str(payload.slot_date),
        },
    )

    # ── Push notification — fire once when period 1 is first created ──────────
    # Sending per-slot would spam students. Period 1 being newly saved signals
    # the teacher has started entering the day's timetable.
    alert = timetable_alert(payload.grade, payload.slot_date, school_today(),
                            payload.is_holiday, payload.comment)
    if is_new_slot and payload.period_number == 1 and alert is not None:
        sp_result = await db.execute(
            select(StudentProfile)
            .join(User, User.id == StudentProfile.user_id)
            .where(
                StudentProfile.grade == payload.grade,
                StudentProfile.school_id == current_teacher.school_id,
                User.is_active == True,
                User.is_approved == True,
                User.deleted_at.is_(None),
            )
        )
        profiles = sp_result.scalars().all()

        # Each role its own screen: the router sends a parent away from
        # /student pages.
        audiences = (
            ("/student/timetable", {p.user_id for p in profiles}),
            ("/parent/timetable", {p.parent_user_id for p in profiles if p.parent_user_id}),
        )
        for route, user_ids in audiences:
            if not user_ids:
                continue
            tokens = [row.fcm_token for row in await db.execute(
                select(User.fcm_token).where(User.id.in_(user_ids), can_receive_push())
            )]
            if tokens:
                notification_service.spawn(notification_service.send_to_tokens(
                    tokens=tokens, title=alert[0], body=alert[1],
                    data={"route": route},
                ))

    return slot


# ─── Grades ────────────────────────────────────────────────────────────────────

@router.get("/grades", response_model=List[GradeResponse])
async def get_grades(
    grade: Optional[int] = Query(None),
    subject: Optional[str] = Query(None),
    student_id: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Retrieve grades with optional filters."""
    query = select(Grade).where(
        Grade.teacher_id == current_teacher.id,
        Grade.school_id == current_teacher.school_id,
    )
    if grade is not None:
        # Filter by class grade via StudentProfile join
        query = query.join(StudentProfile, Grade.student_id == StudentProfile.user_id).where(
            StudentProfile.grade == grade
        )
    if subject:
        query = query.where(Grade.subject == subject)
    if student_id:
        query = query.where(Grade.student_id == student_id)
    rows = (await db.execute(
        query.add_columns(User.username)
        .outerjoin(User, User.id == Grade.student_id)
        .order_by(Grade.created_at.desc()).offset(skip).limit(limit)
    )).all()
    return [
        GradeResponse.model_validate(g).model_copy(update={"student_username": name})
        for g, name in rows
    ]


@router.post("/grades", response_model=GradeResponse, status_code=status.HTTP_201_CREATED)
async def create_grade(
    payload: GradeCreate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    """Record a grade entry and notify the student and their parent via WebSocket.
    Clients should include X-Idempotency-Key (UUID) to prevent accidental double-posting.
    """
    # Cross-school guard: the graded student must belong to this teacher's
    # school, else a teacher could write a grade onto another school's student.
    # Approved and not removed: rejecting a pending sign-up deletes it and,
    # through ON DELETE CASCADE, any mark written on it (2026-12-18).
    target = await db.execute(
        select(StudentProfile)
        .join(User, User.id == StudentProfile.user_id)
        .where(
            StudentProfile.user_id == payload.student_id,
            StudentProfile.school_id == current_teacher.school_id,
            User.is_approved == True,  # noqa: E712
            User.deleted_at.is_(None),
        )
    )
    profile = target.scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail="Student not found.")

    # A mark tied to a test must be for one of this school's offline tests in
    # the student's grade. Any test_id was accepted: a nonexistent one was a
    # 500, another school's earned its test XP. Online tests are marked by the
    # system, never by hand. The type is the server's, not the client's.
    grade_type = GradeType.manual
    if payload.test_id is None:
        payload.subject = await require_subject(
            db, current_teacher.school_id, profile.grade, payload.subject)
    if payload.test_id is not None:
        test = (await db.execute(
            select(Test).where(
                Test.id == payload.test_id,
                Test.school_id == current_teacher.school_id,
                Test.grade == profile.grade,
            )
            # One mark per student per test: two saves at once each deleted
            # the earlier mark and then both inserted (four taps, four marks).
            .with_for_update()
        )).scalar_one_or_none()
        if test is None:
            raise HTTPException(status_code=404, detail="Test not found.")
        if test.test_type != TestType.offline:
            raise HTTPException(
                status_code=409, detail="Online tests are marked automatically.",
            )
        grade_type = GradeType.offline
        # A second mark for the same test is a correction, as in
        # save_offline_grades: replace the earlier mark and take back its XP.
        # Both used to stay, so the test counted twice in averages and a
        # 95% then 100% entry paid 80 + 120 XP (the reason differs by band,
        # so the idempotency key didn't catch it).
        await db.execute(
            delete(Grade).where(
                Grade.test_id == payload.test_id,
                Grade.student_id == payload.student_id,
            )
        )

    grade_obj = Grade(
        **payload.model_dump(exclude={"grade_type"}),
        grade_type=grade_type,
        teacher_id=current_teacher.id,
        school_id=current_teacher.school_id,
    )
    db.add(grade_obj)
    # The delete and the insert commit together, under the test lock.
    # Claimed just before the save, as in mark_attendance (2026-12-17).
    idem_key = f"grade:{current_teacher.id}:{x_idempotency_key}" if x_idempotency_key else None
    if idem_key and not await redis_manager.consume_idempotency_key(idem_key):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate request: this grade entry was already submitted.",
        )
    try:
        await db.commit()
    except Exception:
        if idem_key:
            await redis_manager.release_idempotency_key(idem_key)
        raise
    await db.refresh(grade_obj)
    # The reply, built now: the XP calls below commit, and a racing duplicate
    # award rolls back, which expires grade_obj (a 500 when it was returned).
    reply = GradeResponse.model_validate(grade_obj)

    if payload.test_id is not None:
        await xp_service.revoke_xp(
            db, payload.student_id,
            [XPReason.TEST_SCORE, XPReason.TEST_PERFECT],
            f"test:{payload.test_id}",
        )

    # Award test XP when this grade is tied to a test. Idempotent on
    # (student_id, reason, test:<id>) so regrades don't double-award.
    if payload.test_id is not None and payload.max_marks > 0:
        pct = (payload.marks_obtained / payload.max_marks) * 100
        amount, reason = xp_service.xp_for_test_score(pct)
        if amount > 0:
            await xp_service.award_xp(
                db,
                student_id=payload.student_id,
                reason=reason,
                amount=amount,
                reference_id=f"test:{payload.test_id}",
                description=(
                    f"{payload.subject} test — {pct:.0f}% "
                    f"({payload.marks_obtained}/{payload.max_marks})"
                ),
            )

    # Notify student
    await redis_manager.publish({
        "target_type": "user",
        "user_id": payload.student_id,
        "payload": {
            "event": "grade_added",
            "subject": payload.subject,
            "marks_obtained": payload.marks_obtained,
            "max_marks": payload.max_marks,
        },
    })

    # Notify parent if linked
    profile_result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == payload.student_id)
    )
    profile = profile_result.scalar_one_or_none()
    if profile and profile.parent_user_id:
        await redis_manager.publish({
            "target_type": "user",
            "user_id": profile.parent_user_id,
            "payload": {
                "event": "child_grade_added",
                "subject": payload.subject,
                "marks_obtained": payload.marks_obtained,
                "max_marks": payload.max_marks,
            },
        })

    return reply


# ─── Tests ─────────────────────────────────────────────────────────────────────

async def _tests_with_locked_questions(db: AsyncSession, test_ids: list[int]) -> set[int]:
    """Tests whose questions can no longer change: a student has started one
    (online) or a mark is saved (offline). The same rule update_test_questions
    enforces."""
    if not test_ids:
        return set()
    started = (await db.execute(
        select(TestSubmission.test_id).where(TestSubmission.test_id.in_(test_ids)).distinct()
    )).scalars().all()
    marked = (await db.execute(
        select(Grade.test_id).where(Grade.test_id.in_(test_ids)).distinct()
    )).scalars().all()
    return set(started) | set(marked)


@router.get("/tests", response_model=List[TestResponse])
async def get_tests(
    grade: Optional[int] = Query(None),
    test_type: Optional[TestType] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Retrieve tests for this teacher's school with pagination.

    `test_type` lets marks entry ask for offline papers only: it used to take
    the newest 100 tests of any kind and filter, so once auto-quizzes pushed a
    printed paper past 100 it could no longer be given marks.
    """
    query = select(Test).where(Test.school_id == current_teacher.school_id)
    if grade:
        query = query.where(Test.grade == grade)
    if test_type is not None:
        query = query.where(Test.test_type == test_type)
    result = await db.execute(query.order_by(Test.created_at.desc(), Test.id.desc()).offset(skip).limit(limit))
    tests = result.scalars().all()

    # Tell the app which tests this teacher may change, by the same rule as
    # _require_test_owner (own test, or its creator has left), so it can show
    # other teachers' tests read-only instead of offering edits that fail (#40).
    other_creators = {t.teacher_id for t in tests if t.teacher_id not in (None, current_teacher.id)}
    active_creators: set[int] = set()
    if other_creators:
        active_creators = set((await db.execute(
            select(User.id).where(
                User.id.in_(other_creators),
                User.deleted_at.is_(None),
                User.is_active == True,  # noqa: E712
            )
        )).scalars().all())
    locked = await _tests_with_locked_questions(db, [t.id for t in tests])
    return [
        TestResponse.model_validate(t).model_copy(update={
            "questions_locked": t.id in locked,
            "can_manage": decide_test_change(
                is_creator=t.teacher_id == current_teacher.id,
                same_school=True,  # the listing is school-scoped
                creator_active=t.teacher_id in active_creators,
            ) == "allow",
        })
        for t in tests
    ]


# A chapter file attached when generating a test (the app sends one).
_MAX_TEST_SOURCE_FILES = 3
_MAX_TEST_SOURCE_BYTES = 25 * 1024 * 1024


# Offline tests: the teacher's special instructions for the AI.
# The app allows 1,500 letters. A Hindi or Gujarati letter is up to four
# code points ("क्षि"), and this limit counts code points, so 1,500 refused a
# Hindi teacher after about 375 letters (2026-12-17). The app also stops at
# this many code points, which only emoji-heavy text could reach.
_MAX_INSTRUCTIONS = 6000


@router.post("/tests/generate", response_model=TestResponse, status_code=status.HTTP_201_CREATED)
async def generate_test(
    title: str = Form(...),
    grade: int = Form(...),
    subject: str = Form(...),
    chapter: str = Form(""),
    test_type: str = Form("online"),
    mcq_count: int = Form(5, ge=0, le=MAX_PER_TYPE),
    fill_blank_count: int = Form(3, ge=0, le=MAX_PER_TYPE),
    true_false_count: int = Form(2, ge=0, le=MAX_PER_TYPE),
    match_following_count: int = Form(0, ge=0, le=MAX_PER_TYPE),
    vsa_count: int = Form(2, ge=0, le=MAX_PER_TYPE),
    short_answer_count: int = Form(0, ge=0, le=MAX_PER_TYPE),
    long_answer_count: int = Form(0, ge=0, le=MAX_PER_TYPE),
    diagram_count: int = Form(0, ge=0, le=MAX_PER_TYPE),
    include_numericals: bool = Form(False),
    time_limit_minutes: Optional[int] = Form(None, ge=0, le=180),
    use_database: bool = Form(False),
    instructions: str = Form("", max_length=_MAX_INSTRUCTIONS),
    src_pct_p: int = Form(20, ge=0, le=100),
    src_pct_e: int = Form(20, ge=0, le=100),
    src_pct_np: int = Form(20, ge=0, le=100),
    src_pct_ne: int = Form(20, ge=0, le=100),
    src_pct_ai: int = Form(20, ge=0, le=100),
    source_files: List[UploadFile] = File(default=[]),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """
    AI-powered test generation pipeline:
    1. Optionally pull old test papers + chapter docs from teacher's database
    2. Read any freshly-uploaded source files
    3. Call Claude to generate structured questions
    4. Save test to database
    5. For offline tests, generate a PDF via ReportLab and store in MinIO
    6. Broadcast new test event to the grade
    """
    from sqlalchemy import select as _select
    from app.models.database_models import OldTestPaper, ChapterDocument

    await require_grade_offered(db, current_teacher.school_id, grade)
    # Title and chapter are checked before anything is charged (QA 2026-12-13):
    # neither had a limit, so a title over the 300-character column failed only
    # after the paid AI call, and the chapter, quoted about eight times in the
    # prompt, could make that call as large as the request. Invisible
    # characters are dropped, as in every typed title.
    title = clean_text(title).strip()
    if not title:
        raise HTTPException(status_code=422, detail="Give the test a title.")
    if len(title) > 300:
        raise HTTPException(status_code=422,
                            detail="The test title must be at most 300 characters.")
    chapter = clean_text(chapter).strip()
    if len(chapter) > 300:
        raise HTTPException(status_code=422,
                            detail="The chapter name must be at most 300 characters.")
    # Counts were unbounded: 100,000 MCQs went straight into the AI prompt
    # (and its retries across providers). Per-type limits are on the form
    # fields; this caps the whole paper.
    total_questions = (mcq_count + fill_blank_count + true_false_count
                       + match_following_count + vsa_count + short_answer_count
                       + long_answer_count + diagram_count)
    # Checked here: an unknown type crashed after the hourly limit was charged.
    if test_type not in {t.value for t in TestType}:
        raise HTTPException(status_code=422, detail="Choose an online or an offline test.")
    # An offline paper may be described entirely in the teacher's special
    # instructions ("10 MCQs, 4 long answers of 6 marks…").
    has_instructions = test_type == "offline" and bool(clean_text(instructions).strip())
    if total_questions < 1 and not has_instructions:
        raise HTTPException(status_code=422, detail=(
            "Choose at least one question, or describe the paper in the "
            "special instructions."))
    if total_questions > MAX_QUESTIONS_PER_TEST:
        raise HTTPException(
            status_code=422,
            detail=f"A test can have at most {MAX_QUESTIONS_PER_TEST} questions.",
        )
    # An online test is marked by the app, which can only mark MCQ, true/false,
    # fill-in-the-blank and one-word answers. Match the following was offered
    # online but showed as a bare text box without its columns, and scored 0
    # even when answered perfectly; written answers were refused only by the
    # form. They belong on paper.
    if test_type == "online" and (match_following_count or short_answer_count
                                  or long_answer_count or diagram_count):
        raise HTTPException(
            status_code=422,
            detail=("Match the following, short answer, long answer and diagram "
                    "questions can't be marked online. Make an offline test for them."),
        )

    # Per-teacher quota on this expensive endpoint (AI generation + uploads +
    # OCR + PDF build). Throttles low-rate resource-exhaustion abuse that the
    # generic per-IP nginx limit is too coarse to catch. Mirrors the
    # presentations auto-gen quota for consistency.
    # In the app's spelling before anything is charged ("maths" → "Mathematics"),
    # as homework and marks are (schemas/bounds.Subject); a blank subject is
    # refused here rather than after the quota.
    subject = await require_subject(db, current_teacher.school_id, grade, subject)

    # Uploaded chapter files are checked before the rate limit, storage or the
    # paid call (QA 2026-12-17). They had no type, size or count check: any
    # bytes were stored, named by whatever extension the filename claimed, and
    # sent to Claude. Same rules as a chapter upload to the database.
    real_sources = [f for f in (source_files or []) if f is not None]
    if len(real_sources) > _MAX_TEST_SOURCE_FILES:
        raise HTTPException(
            status_code=422,
            detail=f"Attach at most {_MAX_TEST_SOURCE_FILES} chapter files.")
    checked_sources: list = []  # (bytes, ext)
    for source_file in real_sources:
        reject_if_oversize(source_file, _MAX_TEST_SOURCE_BYTES)
        file_bytes = await source_file.read()
        if not file_bytes:
            continue
        if len(file_bytes) > _MAX_TEST_SOURCE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Each chapter file must be at most {_MAX_TEST_SOURCE_BYTES // (1024 * 1024)} MB.")
        ext = validate_document(file_bytes, source_file.filename or "", {"pdf", "png", "jpg", "webp"})
        checked_sources.append((file_bytes, ext))
    if sum(page_count(raw, ext) for raw, ext in checked_sources) > MAX_TEST_PAGES:
        raise HTTPException(status_code=422, detail=(
            f"The attached files have more than {MAX_TEST_PAGES} pages together. "
            "Attach only the chapter this test is about."))

    _AI_GEN_MAX_PER_HOUR = 20
    if await redis_manager.rate_limit(
        f"rate_limit:ai_gen:test:{current_teacher.id}",
        max_attempts=_AI_GEN_MAX_PER_HOUR,
        window_seconds=3600,
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Generation limit reached ({_AI_GEN_MAX_PER_HOUR}/hour). "
                "Please try again later."
            ),
        )

    params = TestGenerationParams(
        title=title,
        grade=grade,
        subject=subject,
        chapter=chapter,
        test_type=TestType(test_type),
        mcq_count=mcq_count,
        fill_blank_count=fill_blank_count,
        true_false_count=true_false_count,
        match_following_count=match_following_count,
        vsa_count=vsa_count,
        short_answer_count=short_answer_count,
        long_answer_count=long_answer_count,
        diagram_count=diagram_count,
        include_numericals=include_numericals,
        time_limit_minutes=time_limit_minutes if time_limit_minutes is not None else (mcq_count + fill_blank_count + true_false_count + vsa_count + match_following_count),
        src_pct_p=src_pct_p,
        src_pct_e=src_pct_e,
        src_pct_np=src_pct_np,
        src_pct_ne=src_pct_ne,
        src_pct_ai=src_pct_ai,
        board=await school_board(db, current_teacher.school_id),
        instructions=(clean_text(instructions).strip()
                      if test_type == "offline" else ""),
    )

    chapter_files: list = []    # (bytes, ext) — chapter PDFs (primary source)
    old_paper_files: list = []  # (bytes, ext) — old test papers (secondary, chapter-filtered)
    syllabus_chapters: list = []

    # ── Pull files from teacher's knowledge base ──────────────────────────────
    if use_database:
        from app.models.database_models import SyllabusEntry

        # 1. Chapter documents — strict match on grade+subject+chapter name
        mine = (
            ChapterDocument.teacher_id == current_teacher.id,
            ChapterDocument.grade == grade,
            ChapterDocument.subject == subject,
        )
        newest = ChapterDocument.created_at.desc()
        # See core/chapter_match.py: the exact chapter first, else a literal
        # "contains" match.
        chapters = (await db.execute(
            _select(ChapterDocument).where(
                *mine, exact_chapter(ChapterDocument.chapter_name, chapter),
            ).order_by(newest).limit(3)
        )).scalars().all() or (await db.execute(
            _select(ChapterDocument).where(
                *mine, chapter_contains(ChapterDocument.chapter_name, chapter),
            ).order_by(newest).limit(3)
        )).scalars().all()
        too_long = None  # (chapter name, pages)
        for chap in chapters:
            try:
                data = await storage_service.download_file(
                    settings.MINIO_BUCKET_DATABASE, chap.file_key
                )
                # A damaged file stored before uploads were checked is left
                # out, or it would fail the whole test.
                ext = validate_document(data, "", {"pdf", "png", "jpg", "webp"})
                chapter_files.append((data, ext))
                logger.info(f"Loaded chapter doc '{chap.chapter_name}' (id={chap.id})")
            except PdfTooLong as e:
                too_long = too_long or (chap.chapter_name, e.pages)
            except Exception as e:
                logger.warning(f"Could not load chapter doc {chap.id}: {e}")

        if too_long and not chapter_files:
            # Stored before uploads had a page limit. Say so, rather than
            # charge for a test that never saw the chapter.
            raise HTTPException(status_code=422, detail=too_long_message(
                too_long[1], f"Your chapter file “{too_long[0]}”"))

        # 2. Old test papers — fetch by grade+subject only; AI will filter by chapter
        papers_q = _select(OldTestPaper).where(
            OldTestPaper.teacher_id == current_teacher.id,
            OldTestPaper.grade == grade,
            OldTestPaper.subject == subject,
        ).order_by(OldTestPaper.created_at.desc()).limit(5)
        papers_res = await db.execute(papers_q)
        for paper in papers_res.scalars().all():
            try:
                data = await storage_service.download_file(
                    settings.MINIO_BUCKET_DATABASE, paper.file_key
                )
                ext = validate_document(data, "", {"pdf", "png", "jpg", "webp"})
                old_paper_files.append((data, ext))
                logger.info(f"Loaded old test paper id={paper.id} for chapter-filtered use")
            except Exception as e:
                logger.warning(f"Could not load old test paper {paper.id}: {e}")

        chapter_files, old_paper_files, left_out = await run_cpu(
            fit_test_sources, chapter_files, old_paper_files)
        if left_out:
            logger.info("Test sources over %s pages: left out %s file(s)",
                        MAX_TEST_PAGES, left_out)

        # 3. Syllabus — fetch chapter list for scope reference
        syllabus_q = _select(SyllabusEntry).where(
            SyllabusEntry.teacher_id == current_teacher.id,
            SyllabusEntry.grade == grade,
            SyllabusEntry.subject == subject,
        ).limit(1)
        syllabus_res = await db.execute(syllabus_q)
        syl = syllabus_res.scalar_one_or_none()
        if syl and syl.chapters:
            syllabus_chapters = syl.chapters
            logger.info(f"Loaded syllabus: {len(syllabus_chapters)} chapters for scope reference")

        if chapter_files or old_paper_files:
            params.has_database_context = True

    # Freshly uploaded files are chapter content (the teacher attached them
    # for this test). Not stored: nothing ever opened the copy, and those of
    # failed generations, offline papers and second files were never deleted
    # (QA 2026-12-18).
    chapter_files.extend(checked_sources)

    # ── Generate questions ─────────────────────────────────────────────────────
    # Every provider failing (no keys, billing, outage) raised a bare
    # RuntimeError → 500 "Internal server error." (J-20). Tell the teacher
    # it's the AI service, not their input; the log keeps each provider's
    # reason (see ai_service).
    # Release the DB connection while Claude works (minutes): the pool would
    # otherwise run dry with a few AI jobs at once. Nothing is pending here.
    await db.commit()
    # A second tap on Generate ran, and paid for, the same test again (QA
    # 2026-12-19). Held only while the first is being made, so asking for a
    # fresh version of the same test afterwards still works.
    running_key = "gen_test:" + _content_key(
        current_teacher.id, params.model_dump_json(),
        [hashlib.sha256(raw).hexdigest() for raw, _ in checked_sources])
    if not await redis_manager.consume_idempotency_key(
            running_key, ttl_seconds=_GENERATION_MAX_SECONDS):
        raise HTTPException(status_code=409, detail=(
            "That test is already being made. It will appear in your Tests "
            "list when it's ready."))
    try:
        questions = await ai_service.generate_test_questions(
            chapter_files, old_paper_files, syllabus_chapters, params
        )
    except RuntimeError as e:
        logger.error("Test generation failed for teacher=%s: %s",
                     current_teacher.id, e)
        if isinstance(e.__cause__, (TimeoutError, ai_service.AnswerTooLong)):
            # Trying the same again would only be paid for again: a real
            # 100-question paper wasn't done in 285 s, and a 60-question one
            # reached the length limit at the same point (QA 2026-12-18).
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail=("This test was too long for the AI to finish. Ask for "
                        "fewer questions, or split it into two tests."),
            )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=("AI question generation is unavailable right now. "
                    "Please try again in a few minutes; if it keeps "
                    "failing, let your school admin know."),
        )
    finally:
        await redis_manager.release_idempotency_key(running_key)

    # Instructions can ask for any number of questions; the paper's cap holds.
    # The spares of "attempt any 8 of 10" come on top: a 100-question paper
    # lost its last three long answers to this cut (QA 2026-12-18).
    # So do the two that "Include Numericals" adds.
    most = (MAX_QUESTIONS_PER_TEST + (2 if include_numericals else 0)
            + (sum(SPARES.values()) if test_type == "offline" else 0))
    questions = questions[:most]

    # ── Offline paper: shuffle and choices (question-paper skill) ─────────────
    # Questions shuffled within each section and MCQ options shuffled, before
    # anything is stored, so the paper and its answer key share one order.
    # The teacher's short/long counts are what a student attempts.
    choices = paper_choices(params, questions)
    if test_type == "offline":
        questions = shuffle_paper(questions)
    else:
        questions = mark_option_order(questions)

    # ── Total marks calculation ────────────────────────────────────────────────
    # From the questions actually returned (core/paper_marks).
    total_marks = paper_total(questions, offline=(test_type == "offline"),
                              choices=choices)

    # No deadline yet: the window opens when the teacher publishes (see
    # core/quiz_window.py), so review time isn't taken from the students.
    expires_at = None

    # For online tests: 30 seconds per question (see core/test_timing.py).
    # For offline: use the slider value the teacher chose.
    time_limit = (
        online_time_limit_minutes(len(questions))
        if test_type == "online"
        else (params.time_limit_minutes or 0)
    )

    test = Test(
        title=title,
        teacher_id=current_teacher.id,
        grade=grade,
        subject=subject,
        test_type=TestType(test_type),
        questions=questions,
        choices=choices,
        total_marks=total_marks,
        time_limit_minutes=time_limit,
        expires_at=expires_at,
        school_id=current_teacher.school_id,
    )
    db.add(test)
    await db.flush()  # get test.id without committing
    await db.commit()
    await db.refresh(test)

    # #12: online tests are NOT auto-published. A freshly generated AI test is
    # unreviewed — publishing it here let students see and take it (and, with
    # the lost-option-edit bug, could lock in uncorrected questions) before the
    # teacher ever looked at it. It now starts unpublished (is_published default
    # False) and becomes visible only when the teacher publishes it via
    # POST /tests/{id}/publish, which is also where students are announced.

    # For offline tests, generate printable PDF + answer key and store them
    if test_type == "offline":
        try:
            school = await school_branding(db, current_teacher.school_id)
            pdf_bytes = await pdf_service.generate_offline_test_pdf(
                questions, title,
                grade=grade, subject=subject,
                total_marks=total_marks,
                time_limit_minutes=params.time_limit_minutes or 0,
                school=school, choices=choices,
            )
            base = paper_file_base(grade, title, ascii_only=True)
            pdf_key = f"offline_tests/{test.id}/{base}.pdf"
            pdf_url = await storage_service.upload_file("mindforge-pdfs", pdf_key, pdf_bytes)
            test.source_file_url = pdf_url

            ak_bytes = await pdf_service.generate_answer_key_pdf(
                questions, title,
                grade=grade, subject=subject, total_marks=total_marks,
                school=school, choices=choices,
            )
            ak_key = f"offline_tests/{test.id}/{base}_answer_key.pdf"
            ak_url = await storage_service.upload_file("mindforge-pdfs", ak_key, ak_bytes)
            test.answer_key_url = ak_url

            await db.commit()
            await db.refresh(test)
        except Exception:
            pass  # Storage unavailable — test is saved without PDF files

    # A generated test is an unpublished draft: tell staff, so every teacher's
    # Tests list picks it up, but not the grade. Students and parents used to
    # get a "New Test Available" push (and the draft's title on their socket)
    # for a test they couldn't see, then a second one at publish, which is
    # where they are told — skipping students who don't take an optional
    # subject (QA 2026-12-16).
    staff_ids = [row.id for row in (await db.execute(
        select(User.id).where(
            User.school_id == current_teacher.school_id,
            User.role.in_([UserRole.teacher, UserRole.admin]),
            User.is_active == True,  # noqa: E712
            User.deleted_at.is_(None),
        )
    ))]
    await publish_to_users(staff_ids, {
        "event": "new_test_available",
        "test_id": test.id,
        "title": title,
        "subject": subject,
        "test_type": test_type,
    })

    return test


@router.get("/tests/{test_id}", response_model=TestResponse)
async def get_test(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Get a single test by ID (must belong to the calling teacher)."""
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    await _require_test_owner(test, current_teacher, db)
    return TestResponse.model_validate(test).model_copy(update={
        "questions_locked": test.id in await _tests_with_locked_questions(db, [test.id]),
    })


@router.put("/tests/{test_id}/questions", response_model=TestResponse)
async def update_test_questions(
    test_id: int,
    payload: TestQuestionsUpdate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Replace the questions list for a test and recalculate total marks and time limit."""
    # FOR UPDATE: a student's start (FOR SHARE, student.py) and this edit
    # used to interleave — both saw no attempt, both succeeded, and the student
    # was shown the old questions but graded against the new key (10 of 10
    # races, QA 2026-12-12). Now one waits for the other.
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
        .with_for_update()
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    await _require_test_owner(test, current_teacher, db)

    # Locked once anyone has started: changing the key under finished students
    # left scores that no longer matched the paper, and anyone mid-attempt was
    # graded against questions they never saw.
    started = (await db.execute(
        select(func.count()).select_from(TestSubmission).where(TestSubmission.test_id == test.id)
    )).scalar_one()
    if started:
        raise HTTPException(
            status_code=409,
            detail="Students have already started this test, so its questions can no longer be changed.",
        )
    # Offline marks are grades, not submissions, so the lock above never
    # applied: a marked 50-mark paper could be cut to 20, leaving 45/50 marks
    # under a 20-mark test and the sheet refusing to save them again.
    marked = (await db.execute(
        select(func.count()).select_from(Grade).where(Grade.test_id == test.id)
    )).scalar_one()
    if marked:
        raise HTTPException(
            status_code=409,
            detail="Marks have already been entered for this test, so its questions can no longer be changed.",
        )

    questions = payload.questions
    refusal = empty_paper_error(published=test.is_published, questions=questions)
    if refusal:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=refusal)

    # Re-number questions sequentially
    for i, q in enumerate(questions):
        q["id"] = i + 1
        # Every question: known type, text fields as bounded plain text,
        # options as a map (QA 2026-12-13; a malformed one broke the screens).
        problem = clean_edited_question(q, i + 1)
        if problem:
            raise HTTPException(status_code=422, detail=problem)
        # The same rule as generating an online test: these can't be marked
        # online and scored 0 however well answered (QA 2026-12-13).
        if test.test_type == TestType.online and q["type"] in OFFLINE_ONLY_TYPES:
            raise HTTPException(status_code=422, detail=(
                f"Question {i + 1}: {OFFLINE_ONLY_TYPES[q['type']]} questions can't be "
                "marked online. Delete it, or make an offline test."))
        if q["type"] == "mcq":
            problem = clean_edited_mcq(q, i + 1)
            if problem:
                raise HTTPException(status_code=422, detail=problem)

    if test.test_type == TestType.online:
        mark_option_order(questions)  # nobody has started it (checked above)
    total_marks = paper_total(questions, offline=(test.test_type == TestType.offline),
                              choices=test.choices)
    test.questions = questions
    test.total_marks = total_marks
    # Recalculate time for online tests using the same rule the test was made
    # with, so editing questions doesn't silently change the pacing (#17): an
    # auto-quiz keeps 1 min/question + buffer, a manual test keeps 30 sec/question.
    if test.test_type == TestType.online:
        test.time_limit_minutes = (
            auto_quiz_time_limit_minutes(len(questions))
            if test.auto_generated
            else online_time_limit_minutes(len(questions))
        )

    await db.commit()
    await db.refresh(test)
    return test



async def _delete_test_files(db: AsyncSession, test_id: int, source_file_url: Optional[str]) -> None:
    """Remove the files a deleted test leaves in storage (QA 2026-12-17).

    An offline test's printed paper and answer key live under
    `offline_tests/{id}/`; a chapter file uploaded when generating it lives
    under the tests bucket's `sources/`. Both stayed for good after the test
    was deleted. A file another test still points at is kept. Best-effort: the
    test is already gone, so a storage hiccup only logs.
    """
    try:
        await storage_service.delete_prefix("mindforge-pdfs", f"offline_tests/{test_id}/")
    except Exception:
        logger.warning("Could not delete a deleted test's PDFs.", exc_info=True)
    # Stored as "bucket/key" (what upload_file returns).
    bucket, _, key = (source_file_url or "").partition("/")
    if bucket != settings.MINIO_BUCKET_TESTS or not key.startswith("sources/"):
        return
    still_used = (await db.execute(
        select(Test.id).where(Test.source_file_url == source_file_url).limit(1)
    )).scalar_one_or_none()
    if still_used is not None:
        return
    try:
        await storage_service.delete_file(bucket, key)
    except Exception:
        logger.warning("Could not delete a deleted test's chapter file.", exc_info=True)

@router.delete("/tests/{test_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_test(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Permanently delete a test and all its submissions/grades."""
    result = await db.execute(select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id))
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    await _require_test_owner(test, current_teacher, db)

    # Collect affected student IDs from grades before deleting
    grade_rows = await db.execute(
        select(Grade.student_id).where(Grade.test_id == test_id)
    )
    affected_student_ids = {row[0] for row in grade_rows.all()}

    # Explicitly delete all grades linked to this test
    await db.execute(delete(Grade).where(Grade.test_id == test_id))

    school_id, test_grade = test.school_id, test.grade
    source_file_url = test.source_file_url
    # Delete the test (submissions cascade via FK)
    await db.delete(test)
    await db.commit()
    await _delete_test_files(db, test_id, source_file_url)
    # Its XP goes with it (see xp_service.revoke_reference).
    await xp_service.revoke_reference(db, f"test:{test_id}")

    # Tell the test's grade and staff, as publishing does: only students who
    # already had a mark were notified, so everyone else's Tests list kept
    # offering it and Start opened "Test not found". (It went to the whole
    # school until QA 2026-12-12; no other grade lists this test.)
    await publish_to_grade(
        db,
        school_id=school_id,
        grade=test_grade,
        include_staff=True,
        payload={"event": "test_status_changed", "test_id": test_id,
                 "deleted": True},
    )

    # Notify affected students and their parents
    # Batch-fetch all profiles in one query instead of one per student
    if affected_student_ids:
        profiles_result = await db.execute(
            select(StudentProfile).where(StudentProfile.user_id.in_(affected_student_ids))
        )
        profiles_map = {p.user_id: p for p in profiles_result.scalars().all()}

        notify_tasks = []
        for student_id in affected_student_ids:
            notify_tasks.append(redis_manager.publish({
                "target_type": "user",
                "user_id": student_id,
                "payload": {"event": "grade_deleted", "test_id": test_id},
            }))
            profile = profiles_map.get(student_id)
            if profile and profile.parent_user_id:
                notify_tasks.append(redis_manager.publish({
                    "target_type": "user",
                    "user_id": profile.parent_user_id,
                    "payload": {"event": "child_grade_deleted", "test_id": test_id},
                }))
        await asyncio.gather(*notify_tasks)


@router.get("/tests/{test_id}/pdf-urls")
async def get_test_pdf_urls(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Return pre-signed MinIO URLs for the test paper PDF and answer key PDF."""
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    await _require_test_owner(test, current_teacher, db)
    if test.test_type != TestType.offline:
        raise HTTPException(status_code=400, detail="PDF URLs only available for offline tests")

    urls = {}
    if test.source_file_url:
        parts = test.source_file_url.split("/", 1)
        if len(parts) == 2:
            urls["test_pdf_url"] = await storage_service.get_presigned_url(parts[0], parts[1])
    if test.answer_key_url:
        parts = test.answer_key_url.split("/", 1)
        if len(parts) == 2:
            urls["answer_key_pdf_url"] = await storage_service.get_presigned_url(parts[0], parts[1])

    return urls


@router.get("/tests/{test_id}/download-pdf")
async def download_test_pdf(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Generate and stream the test paper PDF directly."""
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    await _require_test_owner(test, current_teacher, db)
    if test.test_type != TestType.offline:
        raise HTTPException(status_code=400, detail="PDF only available for offline tests")

    pdf_bytes = await pdf_service.generate_offline_test_pdf(
        test.questions, test.title,
        grade=test.grade, subject=test.subject,
        total_marks=test.total_marks,
        time_limit_minutes=test.time_limit_minutes or 0,
        school=await school_branding(db, test.school_id), choices=test.choices,
    )
    filename = f"{paper_file_base(test.grade, test.title)}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": attachment(filename)},
    )


@router.get("/tests/{test_id}/download-answer-key")
async def download_answer_key_pdf(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Generate and stream the answer key PDF directly."""
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    await _require_test_owner(test, current_teacher, db)
    if test.test_type != TestType.offline:
        raise HTTPException(status_code=400, detail="PDF only available for offline tests")

    ak_bytes = await pdf_service.generate_answer_key_pdf(
        test.questions, test.title,
        grade=test.grade, subject=test.subject,
        total_marks=test.total_marks,
        school=await school_branding(db, test.school_id), choices=test.choices,
    )
    filename = f"{paper_file_base(test.grade, test.title)}_answer_key.pdf"
    return Response(
        content=ak_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": attachment(filename)},
    )


@router.get("/tests/{test_id}/submissions")
async def get_test_submissions(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """List all finalized student submissions for an online test.

    Lazily finalizes any in-progress attempts whose deadline has passed so
    students who walked away from the app are graded with whatever they had
    saved (or zero) before this list is rendered.
    """
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")

    # Lazy expiry sweep for this test.
    from app.routers.student import _finalize_submission
    now = datetime.now(timezone.utc)
    expired_rows = await db.execute(
        select(TestSubmission).where(
            TestSubmission.test_id == test_id,
            TestSubmission.is_finalized == False,  # noqa: E712
            TestSubmission.attempt_expires_at != None,  # noqa: E711
            TestSubmission.attempt_expires_at <= now,
        )
    )
    for sub in expired_rows.scalars().all():
        await _finalize_submission(
            sub,
            test,
            db,
            auto_submitted=True,
            finalized_at=sub.attempt_expires_at,
        )

    rows = await db.execute(
        select(TestSubmission, User)
        .join(User, User.id == TestSubmission.student_id)
        .where(
            TestSubmission.test_id == test_id,
            TestSubmission.is_finalized == True,  # noqa: E712
        )
        .order_by(func.lower(User.username), User.username)
    )
    return [
        {
            "id": s.id,
            "student_id": s.student_id,
            "student_name": u.username,
            "score": s.score,
            "total_marks": None,  # filled from test
            "submitted_at": s.submitted_at.isoformat(),
            "auto_submitted": s.auto_submitted,
            "missed": is_missed(
                auto_submitted=s.auto_submitted,
                started_at=s.started_at,
                attempt_expires_at=s.attempt_expires_at,
            ),
        }
        for s, u in rows.all()
    ]


@router.get("/tests/{test_id}/submissions/{submission_id}")
async def get_submission_answers(
    test_id: int,
    submission_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """One student's answers on an online test, read-only, as the student's
    review shows them: their option order, their answers, the key and the
    server's verdict per question. Teachers saw only the score, so a right
    answer marked wrong ("Ganges" for Ganga) went unnoticed (QA 2026-12-21).
    The key is always shown: the teacher has it anyway."""
    from app.routers.student import _personalize_questions_for_review, _question_results

    row = (await db.execute(
        select(TestSubmission, Test, User)
        .join(Test, Test.id == TestSubmission.test_id)
        .join(User, User.id == TestSubmission.student_id)
        .where(
            TestSubmission.id == submission_id,
            TestSubmission.test_id == test_id,
            Test.school_id == current_teacher.school_id,
        )
    )).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Submission not found.")
    sub, test, student = row
    # Answers being typed are the student's own until they submit.
    if not sub.is_finalized:
        raise HTTPException(status_code=409, detail="This student is still taking the test.")
    answers = sub.answers or {}
    return {
        "test_id": test.id,
        "title": test.title,
        "subject": test.subject,
        "total_marks": test.total_marks,
        "score": sub.score,
        "student_name": student.username,
        "auto_submitted": bool(sub.auto_submitted),
        "questions": _personalize_questions_for_review(
            test.questions or [], student_id=sub.student_id, test_id=test.id),
        "student_answers": answers,
        "correct": _question_results(
            test, answers, student_id=sub.student_id, test_id=test.id),
        "answers_available_at": None,
        "missed": is_missed(
            auto_submitted=sub.auto_submitted,
            started_at=sub.started_at,
            attempt_expires_at=sub.attempt_expires_at,
        ),
    }


@router.get("/tests/{test_id}/grades")
async def get_test_grades(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """List all offline grades entered for a test (visible to all teachers)."""
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Test not found")

    rows = await db.execute(
        select(Grade, User)
        .join(User, User.id == Grade.student_id)
        .where(Grade.test_id == test_id)
        .order_by(func.lower(User.username), User.username)
    )
    return [
        {
            "id": g.id,
            "student_id": g.student_id,
            "student_name": u.username,
            "marks_obtained": g.marks_obtained,
            "max_marks": g.max_marks,
            "percentage": g.percentage,
        }
        for g, u in rows.all()
    ]


@router.post("/tests/{test_id}/offline-grades", status_code=status.HTTP_201_CREATED)
async def save_offline_grades(
    test_id: int,
    payload: OfflineGradesBulk,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Bulk-save offline test grades for a list of students."""
    # Locked so saves of one test run one at a time: each deletes the earlier
    # marks and inserts new ones, and two at once (a double tap) both
    # inserted, leaving two or three marks for one student.
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
        .with_for_update()
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    await _require_test_owner(test, current_teacher, db)
    if test.test_type != TestType.offline:
        raise HTTPException(status_code=400, detail="Manual grades only allowed for offline tests")

    # Every graded or cleared student must be in this school and in the
    # test's grade.
    entry_ids = [e.student_id for e in payload.grades] + list(payload.cleared)
    if entry_ids:
        valid = {
            row[0] for row in (await db.execute(
                # Approved and not removed, as in create_grade (2026-12-18).
                select(StudentProfile.user_id)
                .join(User, User.id == StudentProfile.user_id)
                .where(
                    StudentProfile.user_id.in_(entry_ids),
                    StudentProfile.school_id == current_teacher.school_id,
                    StudentProfile.grade == test.grade,
                    User.is_approved == True,  # noqa: E712
                    User.deleted_at.is_(None),
                )
            )).all()
        }
        if set(entry_ids) - valid:
            raise HTTPException(status_code=404, detail="One or more students were not found.")
        # An optional-subject paper is marked only for students who take it;
        # clearing a stray mark is still allowed (QA 2026-12-16).
        clause = takes_subject_clause(StudentProfile.additional_subjects, test.subject)
        marked = {e.student_id for e in payload.grades}
        if clause is not None and marked:
            takers = {row[0] for row in (await db.execute(
                select(StudentProfile.user_id).where(
                    StudentProfile.user_id.in_(marked), clause)
            )).all()}
            if marked - takers:
                raise HTTPException(status_code=422, detail=(
                    f"Only students who take {test.subject} can get marks for this test."))
        # Saving again corrects a mark: each save used to add a grade, so a
        # corrected student had two for one test, both counted.
        await db.execute(
            delete(Grade).where(
                Grade.test_id == test_id,
                Grade.student_id.in_(entry_ids),
            )
        )

    saved_grades = []
    for entry in payload.grades:
        if entry.marks_obtained < 0 or entry.marks_obtained > test.total_marks:
            raise HTTPException(
                status_code=400,
                detail=f"marks_obtained must be between 0 and {test.total_marks}"
            )
        grade_obj = Grade(
            student_id=entry.student_id,
            teacher_id=current_teacher.id,
            subject=test.subject,
            chapter=test.title,
            test_id=test_id,
            marks_obtained=entry.marks_obtained,
            max_marks=test.total_marks,
            grade_type=GradeType.offline,
            school_id=test.school_id,
        )
        db.add(grade_obj)
        saved_grades.append((grade_obj, entry.student_id))

    test.is_graded = bool(saved_grades) or (await db.execute(
        select(func.count()).select_from(Grade).where(Grade.test_id == test_id)
    )).scalar_one() > 0
    # Plain values from here on: the XP calls below commit, and on a racing
    # duplicate award they roll back, which expires every loaded row.
    school_id, subject, total_marks, test_grade = (
        test.school_id, test.subject, test.total_marks, test.grade)
    saved = [(e.student_id, e.marks_obtained) for e in payload.grades]
    await db.commit()

    # Test XP, by the same bands as an online test. This route never awarded
    # any, so an offline paper earned nothing. A resaved or cleared mark first
    # takes back what the earlier one paid: the reason differs by band, so the
    # idempotency key alone wouldn't stop 80 + 120 for a 95% then 100% entry.
    for student_id in set(entry_ids):
        await xp_service.revoke_xp(
            db, student_id,
            [XPReason.TEST_SCORE, XPReason.TEST_PERFECT], f"test:{test_id}",
        )
    if total_marks and total_marks > 0:
        for student_id, marks in saved:
            pct = (float(marks) / float(total_marks)) * 100
            amount, reason = xp_service.xp_for_test_score(pct)
            if amount > 0:
                await xp_service.award_xp(
                    db,
                    student_id=student_id,
                    reason=reason,
                    amount=amount,
                    reference_id=f"test:{test_id}",
                    description=(
                        f"{subject} test — {pct:.0f}% "
                        f"({marks}/{total_marks})"
                    ),
                )

    # A cleared mark is gone from the student's (and parent's) Grades.
    for student_id in set(payload.cleared):
        await redis_manager.publish({
            "target_type": "user", "user_id": student_id,
            "payload": {"event": "grade_deleted", "test_id": test_id},
        })
        parent_id = (await db.execute(
            select(StudentProfile.parent_user_id).where(StudentProfile.user_id == student_id)
        )).scalar_one_or_none()
        if parent_id:
            await redis_manager.publish({
                "target_type": "user", "user_id": parent_id,
                "payload": {"event": "child_grade_deleted", "test_id": test_id},
            })

    # Tell the test's grade (students and parents) and staff. Every marks
    # save sent this to the whole school (QA 2026-12-12), so each correction
    # made every phone in every grade refetch its tests.
    await publish_to_grade(
        db,
        school_id=school_id,
        grade=test_grade,
        include_staff=True,
        payload={
            "event": "test_completed",
            "test_id": test_id,
        },
    )

    # Notify each student
    for student_id, marks in saved:
        await redis_manager.publish({
            "target_type": "user",
            "user_id": student_id,
            "payload": {
                "event": "grade_added",
                "subject": subject,
                "marks_obtained": marks,
                "max_marks": total_marks,
            },
        })
        # Notify parent if linked
        profile_result = await db.execute(
            select(StudentProfile).where(StudentProfile.user_id == student_id)
        )
        profile = profile_result.scalar_one_or_none()
        if profile and profile.parent_user_id:
            await redis_manager.publish({
                "target_type": "user",
                "user_id": profile.parent_user_id,
                "payload": {
                    "event": "child_grade_added",
                    "subject": subject,
                    "marks_obtained": marks,
                    "max_marks": total_marks,
                },
            })

    return {"saved": len(saved_grades), "cleared": len(set(payload.cleared))}



@router.post("/tests/{test_id}/publish", status_code=status.HTTP_200_OK)
async def publish_test(
    test_id: int,
    publish: Optional[bool] = Query(
        None, description="The state wanted. Omitted: toggle (older apps)."),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Publish or unpublish a test. Only the creator can publish/unpublish.

    With `publish` the call is idempotent: a double tap on "Publish" used to
    toggle twice and leave the test unpublished. The row is locked so two
    requests at once can't both announce it to students.
    """
    result = await db.execute(
        select(Test).where(Test.id == test_id, Test.school_id == current_teacher.school_id)
        .with_for_update()
    )
    test = result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    if test.teacher_id != current_teacher.id and await _creator_is_active(test, db):
        raise HTTPException(status_code=403, detail="Only the teacher who created this test can publish/unpublish it")
    # J-05: never publish a test with no questions — a student would open an
    # empty paper that auto-submits for 0. Unpublishing an empty test is still
    # allowed (so a mistakenly-emptied published test can be pulled).
    target = (not test.is_published) if publish is None else publish
    if target == test.is_published:
        return {"is_published": test.is_published}
    going_live = target
    refusal = empty_paper_error(
        published=going_live, questions=test.questions, publishing=True
    )
    if refusal:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=refusal)
    test.is_published = target
    start_window_on_first_publish(test)
    await db.commit()
    await db.refresh(test)

    # Publishing is the moment students gain access, so it is the moment they
    # are told. This used to fire at generation for auto-quizzes, which notified
    # students about a quiz no one had reviewed yet.
    if test.is_published:
        await announce_test_to_students(db, test)
    # Every teacher, and the students (and parents) of the test's grade, who
    # can now see (or no longer see) it. No other grade lists this test.
    await publish_to_grade(
        db,
        school_id=test.school_id,
        grade=test.grade,
        include_staff=True,
        payload={
            "event": "test_status_changed",
            "test_id": test_id,
            "is_published": test.is_published,
        },
    )
    return {"is_published": test.is_published}


# ─── Homework ──────────────────────────────────────────────────────────────────


# A homework's roster is the grade's students whose account existed when it was
# set. "Everyone in the grade now" put a student who joined today on yesterday's
# homework, and the teacher could not assign anything until they recorded the
# newcomer as not having done homework they never got. Same rule in the gate,
# the completions screen, its save, and the list's "reviewed" flag.
def _takers_of(subject):
    """Roster filter for homework in `subject`: an optional subject's
    homework is reviewed only for the students who chose it."""
    clause = takes_subject_clause(StudentProfile.additional_subjects, subject)
    return [] if clause is None else [clause]


async def _pending_hw_review_ids(
    grade: int,
    school_id: int,
    today: date,
    db: AsyncSession,
) -> List[int]:
    """Return at most one ID: the *most recent* HW for this grade (any
    teacher) whose completion roster is not yet fully recorded.

    Workflow tasks are grade-wide — any teacher can review any HW — so
    review status is computed across all teachers in the grade.

    Holiday rule: a day is a working day iff a TimetableSlot exists, so HW
    without a due date is reviewed from the next class day after creation;
    homework with one, from its due date (core/homework_review.py). We drive
    review off the HW that came up for review most recently. Older unreviewed HW (rare in
    practice, only happens if review was skipped) are not gated; only the
    most recent one blocks new HW creation.

    Returns [] when the most recent HW is fully reviewed, when no HW has
    ever been created for this grade, or when the grade has no roster.

    `today` is the school-local date (see core/school_time.py).
    """
    year_start = await year_started_at(db, school_id)

    latest = (await db.execute(
        select(Homework)
        .where(
            Homework.grade == grade,
            Homework.school_id == school_id,
            # Set before today and, if it has a due date, due by today
            # (core/homework_review.py).
            *reviewable(Homework, today),
            # Not last year's: this year's class never had it.
            since(Homework.created_at, year_start),
            # "No homework" markers carry no roster to review.
            Homework.is_no_homework == False,  # noqa: E712
        )
        # The one that came up for review most recently: a project due today
        # comes before yesterday's no-due-date homework.
        .order_by(review_day(Homework).desc(), Homework.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    if latest is None:
        return []

    roster_ids = {
        row[0] for row in (await db.execute(
            select(User.id)
            .join(StudentProfile, User.id == StudentProfile.user_id)
            .where(
                StudentProfile.grade == grade,
                StudentProfile.school_id == school_id,
                User.is_active == True,  # noqa: E712
                User.is_approved == True,  # noqa: E712
                # Only those who were here when it was set (note above).
                User.created_at <= latest.created_at,
                *_takers_of(latest.subject),
            )
        )).all()
    }
    if not roster_ids:
        return []

    marked_ids = {
        row[0] for row in (await db.execute(
            select(HomeworkCompletion.student_id)
            .where(HomeworkCompletion.homework_id == latest.id)
        )).all()
    }
    if roster_ids.issubset(marked_ids):
        return []
    return [latest.id]


async def _attendance_required(
    grade: int,
    school_id: int,
    day: date,
    db: AsyncSession,
) -> bool:
    """Whether attendance can be (and so must be) taken for this grade on
    `day`: true iff the grade has at least one non-holiday period scheduled.

    Same rule as `attendance_applicable` in the daily workflow. On a holiday,
    or a day the grade has no lessons, nobody takes attendance — demanding it
    before homework review would leave the review unrecordable, and the
    review gate on new homework closed, for the whole day.
    """
    return (await db.execute(
        select(TimetableSlot.id).where(
            TimetableSlot.grade == grade,
            TimetableSlot.school_id == school_id,
            TimetableSlot.slot_date == day,
            TimetableSlot.is_holiday == False,  # noqa: E712
        ).limit(1)
    )).scalar_one_or_none() is not None


@router.post("/homework", response_model=HomeworkResponse, status_code=status.HTTP_201_CREATED)
async def create_homework(
    payload: HomeworkCreate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Create a homework assignment for a grade.

    Workflow gate: refuses (409) if the grade's most recent homework from a
    previous day has an unfinished completion review (see
    _pending_hw_review_ids). The teacher must close out yesterday's review
    before assigning the next day's work.
    """
    await require_grade_offered(db, current_teacher.school_id, payload.grade)
    payload.subject = await require_subject(
        db, current_teacher.school_id, payload.grade, payload.subject)
    today = school_today()
    if payload.due_date is not None and payload.due_date < today:
        raise HTTPException(
            status_code=422,
            detail="That due date has already passed. Pick today or a later date.",
        )
    # The app's picker stops a year ahead; a typed year (2062 for 2026) made
    # every late completion count as on time for XP (QA 2026-12-12).
    if payload.due_date is not None and payload.due_date > today + timedelta(days=365):
        raise HTTPException(
            status_code=422,
            detail="Pick a due date within a year of today.",
        )
    pending = await _pending_hw_review_ids(
        payload.grade, current_teacher.school_id, today, db
    )
    if pending:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "homework_review_pending",
                "message": (
                    "Record the last homework's completion before assigning "
                    "new homework for this grade."
                ),
                "pending_homework_ids": pending,
            },
        )

    # A linked test must be this school's, for this grade. Any id was stored:
    # a nonexistent one was a 500, another school's sat on the homework.
    if payload.test_id is not None:
        linked = (await db.execute(
            select(Test.id).where(
                Test.id == payload.test_id,
                Test.school_id == current_teacher.school_id,
                Test.grade == payload.grade,
            )
        )).scalar_one_or_none()
        if linked is None:
            raise HTTPException(status_code=404, detail="Test not found.")
    # A double tap (or the app's retry after a lost response) assigned the
    # same homework twice. Identical homework from the same teacher within a
    # minute is refused instead of duplicated.
    if not await redis_manager.consume_idempotency_key(
        "hw:" + _content_key(current_teacher.id, payload.grade, payload.subject,
                             payload.title, payload.description, payload.due_date),
        ttl_seconds=60,
    ):
        raise HTTPException(status_code=409, detail="That homework was just assigned.")

    hw = Homework(
        teacher_id=current_teacher.id,
        grade=payload.grade,
        subject=payload.subject,
        title=payload.title,
        description=payload.description,
        homework_type=payload.homework_type,
        test_id=payload.test_id,
        due_date=payload.due_date,
        school_id=current_teacher.school_id,
    )
    db.add(hw)
    await db.commit()
    await db.refresh(hw)
    # Notify students and parents in the grade, plus staff — the homework
    # list and the dashboard's "Recent Homework" card are school-wide, so
    # every teacher's screen needs to pick this up live.
    await publish_to_grade(
        db,
        school_id=current_teacher.school_id,
        grade=payload.grade,
        include_staff=True,
        payload={
            "event": "homework_added",
            "homework_id": hw.id,
            "grade": hw.grade,
            "title": hw.title,
            "subject": hw.subject,
            "due_date": payload.due_date.isoformat() if payload.due_date else None,
        },
    )
    return hw


@router.post("/homework/none", response_model=HomeworkResponse,
             status_code=status.HTTP_201_CREATED)
async def mark_no_homework(
    payload: NoHomeworkCreate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Record a grade-wide 'no homework today' marker.

    Satisfies the daily 'assign homework' workflow step without creating a
    student-facing assignment. Subject to the same review gate as a real
    assignment — yesterday's review must be closed out first.
    """
    await require_grade_offered(db, current_teacher.school_id, payload.grade)
    today = school_today()
    pending = await _pending_hw_review_ids(
        payload.grade, current_teacher.school_id, today, db
    )
    if pending:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "homework_review_pending",
                "message": (
                    "Record the last homework's completion before marking "
                    "no homework for this grade."
                ),
                "pending_homework_ids": pending,
            },
        )

    hw = Homework(
        teacher_id=current_teacher.id,
        grade=payload.grade,
        subject="—",
        title="No homework",
        description=None,
        homework_type=HomeworkType.written,
        is_no_homework=True,
        school_id=current_teacher.school_id,
    )
    db.add(hw)
    await db.commit()
    await db.refresh(hw)
    # The marker completes the grade's homework step on every teacher's road.
    await publish_to_grade(
        db,
        school_id=current_teacher.school_id,
        grade=payload.grade,
        include_staff=True,
        payload={
            "event": "homework_added",
            "homework_id": hw.id,
            "grade": hw.grade,
            "is_no_homework": True,
        },
    )
    return hw


@router.get("/homework", response_model=List[HomeworkResponse])
async def list_teacher_homework(
    grade: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """List all homework, optionally filtered by grade.

    Homework is shared school-wide: every teacher sees every teacher's
    assignments so any of them can review completion. "No homework" markers
    are workflow-only and excluded from the list. So is last year's homework:
    its students are gone, so finished reviews came back as "Pending" with
    nobody to review."""
    q = select(Homework).where(
        Homework.school_id == current_teacher.school_id,
        since(Homework.created_at,
              await year_started_at(db, current_teacher.school_id)),
        Homework.is_no_homework == False,  # noqa: E712
    )
    if grade is not None:
        q = q.where(Homework.grade == grade)
    q = q.order_by(Homework.created_at.desc())
    homeworks = (await db.execute(q)).scalars().all()
    if not homeworks:
        return []

    # Current roster (active, approved students) for each grade in the list.
    roster_by_grade: dict[int, dict[int, tuple]] = {}
    for g in {h.grade for h in homeworks}:
        roster_by_grade[g] = {
            row[0]: (row[1], row[2]) for row in (await db.execute(
                select(User.id, User.created_at, StudentProfile.additional_subjects)
                .join(StudentProfile, User.id == StudentProfile.user_id)
                .where(
                    StudentProfile.grade == g,
                    StudentProfile.school_id == current_teacher.school_id,
                    User.is_active == True,  # noqa: E712
                    User.is_approved == True,  # noqa: E712
                )
            )).all()
        }

    # Students with a recorded completion status, per homework.
    marked_by_hw: dict[int, set[int]] = {}
    for hw_id, student_id in (await db.execute(
        select(HomeworkCompletion.homework_id, HomeworkCompletion.student_id)
        .where(HomeworkCompletion.homework_id.in_([h.id for h in homeworks]))
    )).all():
        marked_by_hw.setdefault(hw_id, set()).add(student_id)

    # Review is complete when every current roster student has a status —
    # the same rule the daily workflow gate uses (see _pending_hw_review_ids).
    def _reviewed(h: Homework) -> bool:
        roster = {sid for sid, (joined, subjects) in roster_by_grade.get(h.grade, {}).items()
                  if joined <= h.created_at and takes_subject(subjects, h.subject)}
        return bool(roster) and roster.issubset(marked_by_hw.get(h.id, set()))

    return [
        HomeworkResponse(
            id=h.id, teacher_id=h.teacher_id, grade=h.grade, subject=h.subject,
            title=h.title, description=h.description, homework_type=h.homework_type,
            test_id=h.test_id, due_date=h.due_date, created_at=h.created_at,
            review_complete=_reviewed(h),
        )
        for h in homeworks
    ]


@router.delete("/homework/{homework_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_homework(
    homework_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Delete a homework assignment.

    Homework is shared school-wide, so any teacher may delete any assignment.
    """
    result = await db.execute(
        select(Homework).where(
            Homework.id == homework_id,
            Homework.school_id == current_teacher.school_id,
        )
    )
    hw = result.scalar_one_or_none()
    if not hw:
        raise HTTPException(status_code=404, detail="Homework not found")
    grade = hw.grade
    await db.delete(hw)
    await db.commit()
    # Its XP goes with it (see xp_service.revoke_reference).
    await xp_service.revoke_reference(db, f"homework:{homework_id}")
    # The same audience that was told it was assigned: without this the
    # deleted homework stays on their screens until they refresh.
    await publish_to_grade(
        db,
        school_id=current_teacher.school_id,
        grade=grade,
        include_staff=True,
        payload={
            "event": "homework_deleted",
            "homework_id": homework_id,
            "grade": grade,
        },
    )


# ─── Homework completion tracking ─────────────────────────────────────────────

def _locked_absent_ids(absent_ids, existing, today: date) -> set[int]:
    """Students locked as not done (see core/homework_review.py)."""
    return {
        sid for sid in absent_ids
        if locked_absent(
            True,
            existing[sid].completed if sid in existing else None,
            school_today(existing[sid].marked_at) if sid in existing else None,
            today,
        )
    }


async def _build_completions_response(
    homework_id: int,
    db: AsyncSession,
    teacher: User,
) -> HomeworkCompletionsResponse:
    """Internal helper used by both GET and PUT. Builds the wrapped response
    with attendance metadata so the teacher screen can render warnings and
    lock absent rows from a single fetch.
    """
    hw = (await db.execute(
        select(Homework).where(
            Homework.id == homework_id,
            Homework.school_id == teacher.school_id,
        )
    )).scalar_one_or_none()
    if not hw:
        raise HTTPException(status_code=404, detail="Homework not found")

    students = (await db.execute(
        select(User)
        .join(StudentProfile, User.id == StudentProfile.user_id)
        .where(
            StudentProfile.grade == hw.grade,
            StudentProfile.school_id == teacher.school_id,
            User.is_active == True,
            User.is_approved == True,
            User.created_at <= hw.created_at,
            *_takers_of(hw.subject),
        )
        .order_by(func.lower(User.username), User.username)
    )).scalars().all()

    existing = {
        c.student_id: c
        for c in (await db.execute(
            select(HomeworkCompletion).where(
                HomeworkCompletion.homework_id == homework_id
            )
        )).scalars().all()
    }

    # Attendance check uses today (the day the review is happening). A
    # student absent on the review day couldn't have brought their HW back
    # to class, so we lock them as Incomplete on the teacher screen.
    # The HW's due_date is informational only — actual review happens on
    # whatever day the teacher next takes attendance, which may be days
    # later if there have been holidays in between. On a holiday / no-class
    # day there is no attendance to take, so it isn't required.
    attendance_date = school_today()
    attendance_required = await _attendance_required(
        hw.grade, teacher.school_id, attendance_date, db
    )
    att_rows = (await db.execute(
        select(Attendance).where(
            Attendance.grade == hw.grade,
            Attendance.school_id == teacher.school_id,
            Attendance.date == attendance_date,
            not_on_holiday(teacher.school_id),
        )
    )).scalars().all()

    attendance_recorded = len(att_rows) > 0
    absent_student_ids = {
        a.student_id for a in att_rows
        if a.status == AttendanceStatus.absent
    }

    locked_ids = _locked_absent_ids(absent_student_ids, existing, attendance_date)
    students_out = [
        HomeworkCompletionDetail(
            student_id=s.id,
            username=s.username,
            completed=(
                False if s.id in locked_ids
                else (existing[s.id].completed if s.id in existing else False)
            ),
            marked_at=existing[s.id].marked_at if s.id in existing else None,
            was_absent=s.id in locked_ids,
        )
        for s in students
    ]
    return HomeworkCompletionsResponse(
        attendance_date=attendance_date.isoformat(),
        attendance_recorded=attendance_recorded,
        attendance_required=attendance_required,
        students=students_out,
        subject=hw.subject,
        title=hw.title,
    )


@router.get(
    "/homework/{homework_id}/completions",
    response_model=HomeworkCompletionsResponse,
)
async def list_homework_completions(
    homework_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Roster + each student's completion status, plus attendance metadata
    for the homework's assigned date so the teacher screen can render
    warnings and lock absent rows.
    """
    return await _build_completions_response(homework_id, db, current_teacher)


@router.put(
    "/homework/{homework_id}/completions",
    response_model=HomeworkCompletionsResponse,
)
async def upsert_homework_completions(
    homework_id: int,
    payload: HomeworkCompletionBulkUpdate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Bulk insert/update completion rows for one homework.

    Two safety rules enforced server-side (so a stale client can't bypass
    them):
      1. Attendance for today must be recorded for this grade first —
         otherwise return 400. Workflow tasks are sequential: HW review
         depends on attendance. Not applied on a holiday or a day the grade
         has no lessons (see _attendance_required) — there is no attendance
         to take, and requiring it would deadlock the review gate.
      2. Students marked absent today are forced to completed=False
         regardless of payload. They couldn't have done the homework. One
         already recorded as done on an earlier day keeps that.

    Rule 1 is preceded by an enrolment check so an empty grade reports why it
    is empty instead of demanding attendance that cannot be recorded.
    """
    hw = (await db.execute(
        select(Homework).where(
            Homework.id == homework_id,
            Homework.school_id == current_teacher.school_id,
        )
    )).scalar_one_or_none()
    if not hw:
        raise HTTPException(status_code=404, detail="Homework not found")

    # Resolved before the attendance check: a grade with nobody in it can never
    # have attendance rows, so checking attendance first would tell the teacher
    # to "mark attendance" — an action that inserts nothing and leaves them
    # stuck on an error they cannot clear.
    #
    # Doubles as the defence against a crafted payload writing rows for someone
    # else's class: only ids in here are accepted below.
    valid_student_ids = {
        row[0] for row in (await db.execute(
            select(User.id)
            .join(StudentProfile, User.id == StudentProfile.user_id)
            .where(
                StudentProfile.grade == hw.grade,
                StudentProfile.school_id == current_teacher.school_id,
                User.is_active == True,
                User.is_approved == True,
                User.created_at <= hw.created_at,
                *_takers_of(hw.subject),
            )
        )).all()
    }
    if not valid_student_ids:
        who = (f"No student in grade {hw.grade} takes {hw.subject}"
               if optional_code_for(hw.subject)
               else f"No active students are enrolled in grade {hw.grade}")
        raise HTTPException(
            status_code=400,
            detail=f"{who}, so there is no homework status to record.",
        )

    attendance_date = school_today()
    att_rows = (await db.execute(
        select(Attendance).where(
            Attendance.grade == hw.grade,
            Attendance.school_id == current_teacher.school_id,
            Attendance.date == attendance_date,
            not_on_holiday(current_teacher.school_id),
        )
    )).scalars().all()
    if not att_rows and await _attendance_required(
        hw.grade, current_teacher.school_id, attendance_date, db
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Mark attendance for {attendance_date.isoformat()} "
                "before updating homework status."
            ),
        )
    absent_student_ids = {
        a.student_id for a in att_rows
        if a.status == AttendanceStatus.absent
    }

    existing = {
        c.student_id: c
        for c in (await db.execute(
            select(HomeworkCompletion).where(
                HomeworkCompletion.homework_id == homework_id
            )
        )).scalars().all()
    }

    # Track who newly transitioned from "not completed" → "completed" so we
    # award XP exactly once per homework × student. (The XP transaction is
    # also guarded by a unique index keyed on homework_id, but the explicit
    # transition check avoids spurious idempotency-skip work.)
    locked_ids = _locked_absent_ids(absent_student_ids, existing, attendance_date)
    newly_completed_student_ids: list[int] = []
    no_longer_completed_ids: list[int] = []
    for rec in payload.records:
        if rec.student_id not in valid_student_ids:
            continue
        # Force absent students to incomplete regardless of what the client
        # tried to send. See rule 2 above.
        completed = False if rec.student_id in locked_ids else rec.completed
        if rec.student_id in existing:
            was_complete = existing[rec.student_id].completed
            if completed == was_complete:
                # Unchanged: leave who recorded it and when. Another teacher's
                # re-save must not make an earlier day's mark today's.
                continue
            existing[rec.student_id].completed = completed
            existing[rec.student_id].marked_by = current_teacher.id
            if completed and not was_complete:
                newly_completed_student_ids.append(rec.student_id)
            elif was_complete and not completed:
                no_longer_completed_ids.append(rec.student_id)
        else:
            db.add(HomeworkCompletion(
                homework_id=homework_id,
                student_id=rec.student_id,
                completed=completed,
                marked_by=current_teacher.id,
                school_id=current_teacher.school_id,
            ))
            if completed:
                newly_completed_student_ids.append(rec.student_id)
    await db.commit()

    # Award homework XP — on time if marked on or before due_date, late
    # otherwise. No due_date counts as on-time.
    is_on_time = (hw.due_date is None) or (attendance_date <= hw.due_date)
    hw_reason = XPReason.HOMEWORK_ON_TIME if is_on_time else XPReason.HOMEWORK_LATE
    hw_amount = (
        xp_service.HOMEWORK_ON_TIME_XP if is_on_time
        else xp_service.HOMEWORK_LATE_XP
    )
    # A correction from done to not done takes the homework XP back.
    for student_id in no_longer_completed_ids:
        await xp_service.revoke_xp(
            db, student_id=student_id,
            reasons=[XPReason.HOMEWORK_ON_TIME, XPReason.HOMEWORK_LATE],
            reference_id=f"homework:{homework_id}",
        )
    for student_id in newly_completed_student_ids:
        await xp_service.award_xp(
            db,
            student_id=student_id,
            reason=hw_reason,
            amount=hw_amount,
            reference_id=f"homework:{homework_id}",
            description=f"Homework completed: {hw.title}",
        )

    await publish_to_grade(
        db,
        school_id=current_teacher.school_id,
        grade=hw.grade,
        include_staff=True,
        payload={
            "event": "homework_completion_updated",
            "homework_id": homework_id,
            "grade": hw.grade,
        },
    )

    return await _build_completions_response(homework_id, db, current_teacher)


# ─── Daily workflow ───────────────────────────────────────────────────────────

@router.get("/today-workflow")
async def get_today_workflow(
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Per-grade daily workflow snapshot for the teacher dashboard.

    Workflow tasks are *grade-wide*: any teacher can complete a step on
    behalf of the whole grade, so all teachers see the same status. The
    current teacher does not need to be assigned to a slot for the chips
    to turn green.

    Four steps per grade, each with a done/pending/N-A state:
      1. timetable_created — any TimetableSlot exists for this grade ×
         today (creating the slot is the "done" event)
      2. attendance_taken  — Attendance rows recorded for *every* non-
         holiday period in this grade today. When today is a holiday or
         the grade has no class today, this step is N/A
         (`attendance_applicable=False`) and does not block downstream
         steps — any teacher can still advance HW review / assignment.
      3. review_complete   — no pending homework reviews for this grade
         (HW with incomplete completion roster)
      4. tomorrow_hw_assigned — at least one HW created today for this
         grade

    Grades shown = grades that have any TimetableSlot in the past 14
    days (any teacher). This way every teacher sees the same set of
    grades and can act on each step. When that is nobody, the grades
    that have students are shown instead, each waiting on its timetable.

    `is_holiday`: only True when today's timetable for the grade has
    been created and every slot is flagged as a holiday — a grade with
    no slots today is "timetable not created yet", not a holiday.
    """
    today = school_today()
    lookback = today - timedelta(days=14)
    today_start = school_day_start(today)
    year_start = await year_started_at(db, current_teacher.school_id)

    # Today's slots across all teachers — workflow is grade-wide, so
    # any teacher's slot for the grade satisfies "timetable created".
    slots_today = (await db.execute(
        select(TimetableSlot).where(
            TimetableSlot.slot_date == today,
            TimetableSlot.school_id == current_teacher.school_id,
        )
    )).scalars().all()
    today_by_grade: dict[int, list] = {}
    for s in slots_today:
        today_by_grade.setdefault(s.grade, []).append(s)

    # Recently-scheduled grades (any teacher) — so every teacher sees
    # the same set of active grades and can prompt the timetable step
    # before today's slots are created.
    recent_grade_rows = (await db.execute(
        select(TimetableSlot.grade)
        .where(
            TimetableSlot.slot_date >= lookback,
            TimetableSlot.slot_date <= today,
            TimetableSlot.school_id == current_teacher.school_id,
        )
        .distinct()
    )).all()
    recent_grades = {row[0] for row in recent_grade_rows}

    grades_to_show = sorted(set(today_by_grade.keys()) | recent_grades)

    # Every grade with students is on the road too. A grade with no timetable
    # today or recently — in a new school, after a long break, or simply the
    # one nobody has scheduled yet while others have — would otherwise be
    # missing, and so nothing would offer the step that fixes it.
    enrolled_rows = (await db.execute(
        select(StudentProfile.grade)
        .join(User, User.id == StudentProfile.user_id)
        .where(
            User.school_id == current_teacher.school_id,
            User.role == UserRole.student,
            User.is_active == True,  # noqa: E712
            User.is_approved == True,  # noqa: E712
            User.deleted_at.is_(None),
        )
        .distinct()
    )).all()
    grades_to_show = sorted(set(grades_to_show) | {row[0] for row in enrolled_rows})

    grade_results = []
    for grade in grades_to_show:
        slots = today_by_grade.get(grade, [])
        timetable_created = len(slots) > 0

        # Holiday only counts after the teacher actually filled in today's
        # timetable (and marked every slot as holiday).
        is_holiday = (
            timetable_created
            and all(s.is_holiday for s in slots)
        )

        # Attendance: gated on every non-holiday period for the grade
        # today, regardless of which teacher is assigned. Any teacher
        # can record attendance for any period. When the grade has no
        # non-holiday periods today (full holiday or no slots), attendance
        # is N/A — `attendance_applicable=False` — and downstream steps
        # (HW review, HW assignment) are no longer blocked by it.
        expected_periods = sorted({
            s.period_number for s in slots if not s.is_holiday
        })
        # An optional-subject period nobody in the grade takes can't be
        # marked (only takers are), so it doesn't hold the step open.
        for s in slots:
            clause = None if s.is_holiday else takes_subject_clause(
                StudentProfile.additional_subjects, s.subject)
            if clause is None:
                continue
            has_taker = (await db.execute(
                select(StudentProfile.user_id)
                .join(User, User.id == StudentProfile.user_id)
                .where(
                    StudentProfile.school_id == current_teacher.school_id,
                    StudentProfile.grade == grade,
                    User.is_active == True,  # noqa: E712
                    User.is_approved == True,  # noqa: E712
                    User.deleted_at.is_(None),
                    clause,
                ).limit(1)
            )).scalar_one_or_none()
            if has_taker is None and s.period_number in expected_periods:
                expected_periods.remove(s.period_number)
        attendance_applicable = len(expected_periods) > 0

        recorded_periods = []
        if expected_periods:
            att_rows = (await db.execute(
                select(Attendance.period).where(
                    Attendance.grade == grade,
                    Attendance.school_id == current_teacher.school_id,
                    Attendance.date == today,
                    Attendance.period.in_(expected_periods),
                ).distinct()
            )).all()
            recorded_periods = sorted({row[0] for row in att_rows})
        attendance_taken = (
            attendance_applicable
            and set(expected_periods).issubset(set(recorded_periods))
        )

        # HW review and assignment are grade-wide tasks that any teacher
        # can complete on any day — including holidays and days the
        # teacher has no class. Compute them unconditionally so the car
        # can advance even when attendance is N/A.
        pending = await _pending_hw_review_ids(
            grade, current_teacher.school_id, today, db
        )
        # Only real assignments are reviewable — "no homework" markers carry
        # no roster, so they don't make the review step applicable.
        prior_hw_count = (await db.execute(
            select(func.count()).select_from(Homework).where(
                Homework.grade == grade,
                Homework.school_id == current_teacher.school_id,
                *reviewable(Homework, today),
                since(Homework.created_at, year_start),
                Homework.is_no_homework == False,  # noqa: E712
            )
        )).scalar_one()
        review_applicable = prior_hw_count > 0
        review_complete = review_applicable and len(pending) == 0

        # "Assign new HW" is done when any teacher has created homework
        # today for this grade, regardless of due_date — the daily task
        # is the act of assigning, not when it falls due.
        tomorrow_hw_count = (await db.execute(
            select(func.count()).select_from(Homework).where(
                Homework.grade == grade,
                Homework.school_id == current_teacher.school_id,
                Homework.created_at >= today_start,
            )
        )).scalar_one()
        tomorrow_hw_assigned = tomorrow_hw_count > 0

        # A step is "satisfied for routing" if it's done OR not applicable.
        # This lets the car advance past N/A steps (e.g. attendance on a
        # holiday) without marking them green.
        attendance_step_satisfied = attendance_taken or not attendance_applicable
        review_step_satisfied = (not review_applicable) or review_complete

        if not timetable_created:
            next_step = "create_timetable"
        elif attendance_applicable and not attendance_taken:
            next_step = "take_attendance"
        elif review_applicable and not review_complete:
            next_step = "review_homework"
        elif not tomorrow_hw_assigned:
            next_step = "assign_homework"
        elif is_holiday:
            next_step = "holiday"
        else:
            next_step = "done"

        progress_total = max(len(expected_periods), 0)

        grade_results.append({
            "grade": grade,
            "is_holiday": is_holiday,
            "timetable_created": timetable_created,
            "expected_periods": expected_periods,
            "recorded_periods": recorded_periods,
            "attendance_taken": attendance_taken,
            "attendance_applicable": attendance_applicable,
            "attendance_progress": f"{len(recorded_periods)}/{progress_total}",
            "pending_review_homework_ids": pending,
            "review_applicable": review_applicable,
            "review_complete": review_complete,
            "tomorrow_hw_assigned": tomorrow_hw_assigned,
            "can_assign_new_homework": attendance_step_satisfied and review_step_satisfied,
            "next_step": next_step,
        })

    # A holiday is something declared: every grade whose timetable exists
    # today is flagged as one. No timetable at all is not a holiday.
    timetabled = [g for g in grade_results if g["timetable_created"]]
    return {
        "date": today.isoformat(),
        "is_holiday_for_teacher": bool(timetabled)
        and all(g["is_holiday"] for g in timetabled),
        "grades": grade_results,
    }


# ─── Broadcast ────────────────────────────────────────────────────────────────

@router.post("/broadcast", response_model=BroadcastResponse, status_code=status.HTTP_201_CREATED)
async def send_broadcast(
    payload: BroadcastCreate,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Broadcast a message to all users or a specific grade."""
    if payload.target_type == "grade" and payload.target_grade is not None:
        await require_grade_offered(db, current_teacher.school_id, payload.target_grade)
    if not await redis_manager.consume_idempotency_key(
        "bc:" + _content_key(current_teacher.id, payload.target_type,
                             payload.target_grade, payload.title, payload.message),
        ttl_seconds=60,
    ):
        raise HTTPException(status_code=409, detail="That message was just sent.")
    bc = Broadcast(
        sender_id=current_teacher.id,
        title=payload.title,
        message=payload.message,
        target_type=payload.target_type,
        target_grade=payload.target_grade,
        school_id=current_teacher.school_id,
    )
    db.add(bc)
    await db.commit()
    await db.refresh(bc)

    ws_payload = {
        "event": "message_broadcast",
        "broadcast_id": bc.id,
        "title": bc.title,
        "message": bc.message,
        "sender": current_teacher.username,
    }

    # Mirror the push-notification audience exactly: a grade broadcast goes to
    # that grade's students/parents, and to *all* staff regardless of grade so
    # the shared teacher announcement list stays in sync. A school-wide
    # broadcast goes to everyone in the school — not `broadcast_all`, which
    # would also hit users of other schools sharing the instance.
    if payload.target_type == "grade" and payload.target_grade is not None:
        await publish_to_grade(
            db,
            school_id=current_teacher.school_id,
            grade=payload.target_grade,
            include_staff=True,
            payload=ws_payload,
        )
    else:
        await publish_to_school(
            db, school_id=current_teacher.school_id, payload=ws_payload
        )

    # ── Push notifications for broadcast ─────────────────────────────────────
    # Every broadcast reaches all teachers (so staff stay in the loop and see
    # it in their shared broadcast list) plus the targeted students/parents.
    # Each role gets a route into its own broadcast screen.
    notif_title = payload.title
    notif_body  = payload.message[:200]  # cap body length for display

    # Students + parents: the whole school for an "all" broadcast, or just the
    # target grade's roster for a grade broadcast.
    sp_query = (
        select(StudentProfile)
        .join(User, User.id == StudentProfile.user_id)
        .where(
            StudentProfile.school_id == current_teacher.school_id,
            User.is_active == True,  # noqa: E712
            User.is_approved == True,  # noqa: E712
            User.deleted_at.is_(None),
        )
    )
    if payload.target_type == "grade" and payload.target_grade is not None:
        sp_query = sp_query.where(StudentProfile.grade == payload.target_grade)
    profiles = (await db.execute(sp_query)).scalars().all()
    student_ids = {p.user_id for p in profiles}
    parent_ids = {p.parent_user_id for p in profiles if p.parent_user_id}

    # Every active teacher except the sender — regardless of the target grade.
    teacher_ids = {
        row.id for row in (await db.execute(
            select(User.id).where(
                User.role == UserRole.teacher,
                User.school_id == current_teacher.school_id,
                User.id != current_teacher.id,
                User.is_active == True,  # noqa: E712
                User.is_approved == True,  # noqa: E712
                User.deleted_at.is_(None),
            )
        ))
    }

    async def _push(user_ids: set[int], route: str):
        if not user_ids:
            return
        tokens = [
            row.fcm_token for row in (await db.execute(
                select(User.fcm_token)
                .where(User.id.in_(user_ids), can_receive_push())
            ))
        ]
        if tokens:
            notification_service.spawn(notification_service.send_to_tokens(
                tokens=tokens,
                title=notif_title,
                body=notif_body,
                data={"route": route},
            ))

    # Each role's own screen: parents used to get "/student/broadcasts", which
    # the router bounces a parent away from. Theirs is the Announcements tab.
    await _push(student_ids, "/student/broadcasts")
    await _push(parent_ids, "/parent/homework?tab=1")
    await _push(teacher_ids, "/teacher/broadcasts")

    return BroadcastResponse(
        id=bc.id,
        sender_id=bc.sender_id,
        sender_username=current_teacher.username,
        title=bc.title,
        message=bc.message,
        target_type=bc.target_type,
        target_grade=bc.target_grade,
        created_at=bc.created_at,
    )


@router.get("/broadcast", response_model=List[BroadcastResponse])
async def list_teacher_broadcasts(
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
    # Newest first, a page at a time: the whole history (every year) was sent
    # on each open — 16 MB for 15,000 broadcasts (load test 2026-12-12).
    skip: int = Query(0, ge=0, le=1_000_000),
    limit: int = Query(BROADCAST_PAGE_SIZE, ge=1, le=BROADCAST_PAGE_SIZE),
):
    """List all broadcasts school-wide.

    Broadcasts are shared: every teacher sees every teacher's broadcasts,
    each labelled with its actual sender.
    """
    result = await db.execute(
        select(Broadcast, User.username)
        .join(User, User.id == Broadcast.sender_id)
        .where(Broadcast.school_id == current_teacher.school_id)
        .order_by(Broadcast.created_at.desc(), Broadcast.id.desc())
        .offset(skip).limit(limit)
    )
    return [
        BroadcastResponse(
            id=b.id,
            sender_id=b.sender_id,
            sender_username=sender_username,
            title=b.title,
            message=b.message,
            target_type=b.target_type,
            target_grade=b.target_grade,
            created_at=b.created_at,
        )
        for b, sender_username in result.all()
    ]


@router.delete("/broadcast/{broadcast_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_teacher_broadcast(
    broadcast_id: int,
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """Delete a broadcast you sent. (The admin can delete any; see admin.py.)

    Push notifications already delivered can't be recalled; the broadcast
    leaves every in-app list.
    """
    from app.services.broadcast_service import delete_broadcast
    await delete_broadcast(db, broadcast_id, current_teacher)


# ─── Dashboard Summary ─────────────────────────────────────────────────────────

@router.get("/dashboard-summary")
async def get_teacher_dashboard_summary(
    db: AsyncSession = Depends(get_db),
    current_teacher: User = Depends(get_current_teacher),
):
    """
    Single aggregated endpoint for the teacher dashboard.
    Returns my_timetable, broadcasts, homework, grades, and test_count — in one round trip.
    Tests are returned as a count only (no questions payload) to keep the response fast.
    """
    # My timetable slots
    my_timetable = (await db.execute(
        select(TimetableSlot)
        .where(TimetableSlot.teacher_id == current_teacher.id)
        .order_by(TimetableSlot.slot_date, TimetableSlot.period_number)
    )).scalars().all()

    # Broadcasts are shared school-wide: every teacher sees every teacher's
    # broadcasts (50 most recent), each labelled with its actual sender.
    broadcasts_raw = (await db.execute(
        select(Broadcast, User.username)
        .join(User, User.id == Broadcast.sender_id)
        .where(Broadcast.school_id == current_teacher.school_id)
        .order_by(Broadcast.created_at.desc())
        .limit(50)
    )).all()
    broadcasts = [
        BroadcastResponse(
            id=b.id, sender_id=b.sender_id, sender_username=sender_username,
            title=b.title, message=b.message, target_type=b.target_type,
            target_grade=b.target_grade, created_at=b.created_at,
        )
        for b, sender_username in broadcasts_raw
    ]

    # Homework school-wide (30 most recent) — shared across all teachers.
    # "No homework" markers are workflow-only, so they're excluded here.
    homework = (await db.execute(
        select(Homework)
        .where(
            Homework.school_id == current_teacher.school_id,
            Homework.is_no_homework == False,  # noqa: E712
        )
        .order_by(Homework.created_at.desc())
        .limit(30)
    )).scalars().all()

    # Grades recorded by this teacher (100 most recent, sufficient for chart)
    grades = (await db.execute(
        select(Grade)
        .where(Grade.teacher_id == current_teacher.id)
        .order_by(Grade.created_at.desc())
        .limit(100)
    )).scalars().all()

    # Test count only — the dashboard only shows the count, not full question data.
    # Fetching full test questions (large JSON blobs) is extremely slow and
    # unnecessary here.
    test_count_row = (await db.execute(
        select(func.count()).select_from(Test)
        .where(Test.school_id == current_teacher.school_id)
    )).scalar()

    return {
        "my_timetable": [TimetableSlotResponse.model_validate(s) for s in my_timetable],
        "broadcasts": broadcasts,
        "homework": [HomeworkResponse.model_validate(h) for h in homework],
        "grades": [GradeResponse.model_validate(g) for g in grades],
        "test_count": test_count_row or 0,
    }
