"""
Parent router — all endpoints require parent role.
Parents can view their linked child's attendance, timetable, grades, and fees.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select

from app.core.fee_math import balance_due
from app.core.payment_details import payable
from app.core.optional_subjects import hide_untaken, takes_subject
from app.core.database import get_db
from app.core.security import get_current_parent
from app.core.academic_year import since, year_started_at
from app.core.holiday_attendance import not_on_holiday
from app.core.school_time import parse_iso_date, school_today
from app.core.slot_teacher import slot_teacher_join
from app.core.year_label import make_year_label, school_year_start
from app.core.mpin_guard import mpin_matches
from app.models.grade import GradeType
from app.models.attendance import Attendance, AttendanceStatus
from app.models.fees import FeePayment, FeeStructure, PaymentInfo
from app.models.grade import Grade
from app.models.test import Test
from app.models.timetable import TimetableConfig, TimetableSlot
from app.models.user import StudentProfile, User
from sqlalchemy.orm import aliased
from app.schemas.attendance import AttendanceResponse, AttendanceSummary
from app.schemas.user import AdminMpinUpdate
from app.schemas.fees import FeePaymentResponse, PaymentInfoResponse, StudentFeeSummary
from app.schemas.grade import GradeResponse
from app.schemas.test import TestResponse
from app.schemas.timetable import TimetableSlotWithTeacherResponse
from app.schemas.presentation import PresentationListItem
from app.schemas.homework import (
    HomeworkResponse,
    BroadcastResponse,
    StudentHomeworkCompletion,
)
from app.models.homework import Homework, HomeworkCompletion, Broadcast

router = APIRouter()


# ─── Profile / MPIN ───────────────────────────────────────────────────────────

@router.put("/profile/mpin", status_code=status.HTTP_200_OK)
async def change_parent_mpin(
    payload: AdminMpinUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
):
    """Change the parent's MPIN after verifying the current one.

    ``AdminMpinUpdate`` validates the shape of ``current_mpin`` and enforces the
    weak-MPIN blocklist on ``new_mpin`` (422 on a predictable PIN) — the same
    strength gate registration and admin resets use."""
    from app.core.security import (
        hash_mpin_async, issue_session, revoke_all_sessions,
    )

    # current_mpin is already shape-validated (6 digits) by the schema, so the
    # bcrypt call can't overflow.
    if not await mpin_matches(current_parent, payload.current_mpin, request):
        raise HTTPException(status_code=400, detail="Current MPIN is incorrect.")

    result = await db.execute(select(User).where(User.id == current_parent.id))
    parent_user = result.scalar_one()
    parent_user.mpin_hash = await hash_mpin_async(payload.new_mpin)
    # End every session, including this one, then hand the caller a new pair —
    # changing a suspected-leaked MPIN has to kick whoever else holds a token.
    revoke_all_sessions(parent_user)
    await db.commit()
    return {"message": "MPIN updated successfully.", **issue_session(parent_user)}


async def _get_child_profile(
    parent: User, db: AsyncSession, child_id: Optional[int] = None,
) -> StudentProfile:
    """The linked child a request is about.

    A parent can have several children in the school — registration links a
    second student to an existing parent — and every endpoint here used to
    expect exactly one, so a second child made them all 500s. `child_id` picks
    one; without it the first (lowest id) is used, so one-child families and
    older apps that never send it see no change. Another family's child is a
    404, the same as no child at all.
    """
    query = (
        select(StudentProfile)
        .join(User, User.id == StudentProfile.user_id)
        .where(StudentProfile.parent_user_id == parent.id, User.deleted_at.is_(None))
    )
    if child_id is not None:
        query = query.where(StudentProfile.user_id == child_id)
    profile = (await db.execute(
        query.order_by(StudentProfile.user_id).limit(1)
    )).scalar_one_or_none()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No child account is linked to this parent account.",
        )
    return profile


# Every child endpoint takes it; see _get_child_profile.
_CHILD_ID = Query(None, description="Which linked child; defaults to the first.")


@router.get("/children")
async def list_children(
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
):
    """The parent's linked children, for the app's child switcher."""
    rows = (await db.execute(
        select(User.id, User.username, User.profile_pic_url, StudentProfile.grade)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .where(StudentProfile.parent_user_id == current_parent.id, User.deleted_at.is_(None))
        .order_by(User.id)
    )).all()
    return [
        {"student_id": r.id, "username": r.username,
         "profile_pic_url": r.profile_pic_url, "grade": r.grade}
        for r in rows
    ]


# ─── Attendance ────────────────────────────────────────────────────────────────

@router.get("/child/attendance", response_model=List[AttendanceResponse])
async def get_child_attendance(
    period: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """Get child's attendance records."""
    profile = await _get_child_profile(current_parent, db, child_id)
    query = select(Attendance).where(
        Attendance.student_id == profile.user_id,
        not_on_holiday(profile.school_id),
    )
    if period:
        query = query.where(Attendance.period == period)
    result = await db.execute(query.order_by(Attendance.date.desc(), Attendance.period, Attendance.id).offset(skip).limit(limit))
    return result.scalars().all()


@router.get("/child/attendance/summary", response_model=AttendanceSummary)
async def get_child_attendance_summary(
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """Get aggregated attendance stats for the child."""
    profile = await _get_child_profile(current_parent, db, child_id)
    # The student's own cut-offs: this year only, and no holidays. Without the
    # year, parent and child saw different percentages after a year change.
    counted = (
        Attendance.student_id == profile.user_id,
        since(Attendance.created_at, await year_started_at(db, profile.school_id)),
        not_on_holiday(profile.school_id),
    )
    result = await db.execute(select(func.count(Attendance.id)).where(*counted))
    total = result.scalar() or 0
    present_result = await db.execute(
        select(func.count(Attendance.id)).where(
            *counted,
            Attendance.status == AttendanceStatus.present,
        )
    )
    present = present_result.scalar() or 0
    absent = total - present
    percentage = round((present / total * 100) if total > 0 else 0.0, 2)

    return AttendanceSummary(
        student_id=profile.user_id,
        total_classes=total,
        present_count=present,
        absent_count=absent,
        attendance_percentage=percentage,
    )


# ─── Timetable ─────────────────────────────────────────────────────────────────

@router.get("/child/timetable", response_model=List[TimetableSlotWithTeacherResponse])
async def get_child_timetable(
    date: str = Query(...),  # YYYY-MM-DD
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """Get the timetable for the child's grade on a specific date."""
    slot_date = parse_iso_date(date)
    profile = await _get_child_profile(current_parent, db, child_id)

    config_result = await db.execute(
        select(TimetableConfig).where(TimetableConfig.school_id == profile.school_id)
    )
    config = config_result.scalar_one_or_none()
    period_time_map: dict[int, tuple[str, str]] = {}
    if config and config.period_times:
        for pt in config.period_times:
            period_time_map[pt["period"]] = (pt["start"], pt["end"])

    TeacherUser = aliased(User, name="teacher")
    rows = (await db.execute(
        select(TimetableSlot, TeacherUser.username)
        .outerjoin(TeacherUser, slot_teacher_join(TimetableSlot, TeacherUser, school_today()))
        .where(TimetableSlot.grade == profile.grade,
               TimetableSlot.school_id == profile.school_id,
               TimetableSlot.slot_date == slot_date)
        .order_by(TimetableSlot.period_number)
    )).all()

    enriched = []
    for slot, teacher_username in rows:
        cfg_times = period_time_map.get(slot.period_number)
        enriched.append(TimetableSlotWithTeacherResponse(
            id=slot.id,
            grade=slot.grade,
            slot_date=str(slot.slot_date),
            period_number=slot.period_number,
            subject=slot.subject,
            teacher_id=slot.teacher_id if teacher_username is not None else None,
            teacher_username=teacher_username,
            start_time=str(slot.start_time)[:5] if slot.start_time else (cfg_times[0] if cfg_times else None),
            end_time=str(slot.end_time)[:5] if slot.end_time else (cfg_times[1] if cfg_times else None),
            is_holiday=slot.is_holiday,
            comment=slot.comment,
        ))
    return enriched


# ─── Grades ────────────────────────────────────────────────────────────────────

@router.get("/child/grades", response_model=List[GradeResponse])
async def get_child_grades(
    subject: Optional[str] = Query(None),
    grade_type: Optional[GradeType] = Query(None),  # online | offline | manual
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """Get the child's grades."""
    from app.routers.student import _sweep_missed_tests_for_grade, _attach_class_stats

    profile = await _get_child_profile(current_parent, db, child_id)
    # Surface 0s for online tests the child missed within the 48h window.
    await _sweep_missed_tests_for_grade(profile.grade, profile.school_id, db)
    query = select(Grade).where(Grade.student_id == profile.user_id)
    if subject:
        query = query.where(Grade.subject == subject)
    if grade_type:
        query = query.where(Grade.grade_type == grade_type)
    result = await db.execute(query.order_by(Grade.created_at.desc(), Grade.id.desc()).offset(skip).limit(limit))
    grades = result.scalars().all()
    # Class high/low is computed across the child's grade cohort in the school,
    # so a parent sees the real class figures, not the child's own min/max (#19).
    return await _attach_class_stats(db, grades, profile.school_id)


# ─── Presentation progress (the chosen child's grade) ──────────────────────────

@router.get("/child/presentations", response_model=List[PresentationListItem])
async def get_child_presentations(
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
) -> List[PresentationListItem]:
    """In-progress presentation decks for the chosen child's grade, so the
    parent sees which chapter each teacher is on. Scoped to that child's
    grade + school (cross-family children are already a 404 via the resolver)."""
    from app.routers.presentations import in_progress_presentation_items

    profile = await _get_child_profile(current_parent, db, child_id)
    items = await in_progress_presentation_items(
        db, school_id=profile.school_id, grade=profile.grade
    )
    # Not an optional subject the child didn't choose (QA 2026-12-16).
    return [i for i in items if takes_subject(profile.additional_subjects, i.subject)]


# ─── Tests ─────────────────────────────────────────────────────────────────────

@router.get("/child/tests", response_model=List[TestResponse])
async def get_child_tests(
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """Get all tests (online + offline) for the child's grade."""
    from app.routers.student import _sweep_missed_tests_for_grade, _tests_without_answers

    profile = await _get_child_profile(current_parent, db, child_id)
    await _sweep_missed_tests_for_grade(profile.grade, profile.school_id, db)
    result = await db.execute(hide_untaken(
        select(Test)
        .where(Test.grade == profile.grade,
               Test.school_id == profile.school_id,
        since(Test.created_at, await year_started_at(db, profile.school_id)),
               Test.is_published == True),
        # Not optional-subject tests the child doesn't take.
        Test.subject, profile.additional_subjects,
    ).order_by(Test.created_at.desc()))
    # Never the answer key: it went to the parent for every published test,
    # including ones the child had not yet taken.
    return _tests_without_answers(result.scalars().all())


# ─── Fees ──────────────────────────────────────────────────────────────────────

@router.get("/fees", response_model=StudentFeeSummary)
async def get_child_fees(
    academic_year: Optional[str] = Query(None, max_length=20, description="e.g. '2024-25'"),
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """Get the child's fee summary including total, paid, and balance due."""
    profile = await _get_child_profile(current_parent, db, child_id)

    # Determine academic year — use the active year from DB, fall back to calendar heuristic
    if not academic_year:
        from app.models.academic_year import AcademicYear
        from datetime import date
        ay_result = await db.execute(
            select(AcademicYear).where(
                AcademicYear.is_current == True,
                AcademicYear.school_id == profile.school_id,
            )
        )
        current_ay = ay_result.scalar_one_or_none()
        if current_ay:
            academic_year = current_ay.year_label
        else:
            academic_year = make_year_label(school_year_start(school_today()))

    # Fetch fee structure for this grade/year
    structure_result = await db.execute(
        select(FeeStructure).where(
            FeeStructure.grade == profile.grade,
            FeeStructure.school_id == profile.school_id,
            FeeStructure.academic_year == academic_year,
        )
    )
    structure = structure_result.scalar_one_or_none()

    # Calculate fee based on student's actual additional subjects only
    if structure:
        base_amount = structure.base_amount
        economics_fee = 0.0
        computer_fee = 0.0
        ai_fee = 0.0
        for subj in (profile.additional_subjects or []):
            if subj == "economics":
                economics_fee = structure.economics_fee
            elif subj == "computer":
                computer_fee = structure.computer_fee
            elif subj == "ai":
                ai_fee = structure.ai_fee
        total_fee = base_amount + economics_fee + computer_fee + ai_fee
    else:
        base_amount = economics_fee = computer_fee = ai_fee = total_fee = 0.0

    # Fetch all payments
    payments_result = await db.execute(
        select(FeePayment)
        .where(FeePayment.student_id == profile.user_id)
        .order_by(FeePayment.paid_at.desc())
    )
    payments = payments_result.scalars().all()
    total_paid = round(sum(p.amount for p in payments), 2)

    # Fetch all payment options and resolve QR presigned URLs
    pi_result = await db.execute(
        select(PaymentInfo)
        .where(PaymentInfo.school_id == profile.school_id)
        .order_by(PaymentInfo.slot)
    )
    payment_options_raw = pi_result.scalars().all()

    payment_options = []
    for pi in payment_options_raw:
        # The schema gives qr_code_url as a media-proxy URL.
        option = PaymentInfoResponse.model_validate(pi)
        # An option with no account, UPI ID or QR has nothing to pay to.
        if payable(option):
            payment_options.append(option)

    student_name = (await db.execute(
        select(User.username).where(User.id == profile.user_id)
    )).scalar_one_or_none()

    return StudentFeeSummary(
        student_id=profile.user_id,
        student_name=student_name,
        academic_year=academic_year,
        grade=profile.grade,
        total_fee=total_fee,
        total_paid=total_paid,
        balance_due=balance_due(total_fee, total_paid),
        fee_set=structure is not None,
        base_amount=base_amount,
        economics_fee=economics_fee,
        computer_fee=computer_fee,
        ai_fee=ai_fee,
        payments=[FeePaymentResponse.model_validate(p) for p in payments],
        payment_options=payment_options,
    )


# ─── Homework ──────────────────────────────────────────────────────────────────

@router.get("/child/homework", response_model=List[HomeworkResponse])
async def get_child_homework(
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """List all homework assigned to the linked child's grade."""
    child_profile = await _get_child_profile(current_parent, db, child_id)

    hw_result = await db.execute(hide_untaken(
        select(Homework)
        .where(
            Homework.grade == child_profile.grade,
            Homework.school_id == child_profile.school_id,
            since(Homework.created_at, await year_started_at(db, child_profile.school_id)),
            # Set after the child joined, as on the teacher's review roster
            # (see student.get_student_homework).
            Homework.created_at >= select(User.created_at)
                .where(User.id == child_profile.user_id).scalar_subquery(),
            Homework.is_no_homework == False,  # noqa: E712
        ),
        Homework.subject, child_profile.additional_subjects,
    ).order_by(Homework.created_at.desc()))
    return hw_result.scalars().all()


@router.get(
    "/child/homework/completions",
    response_model=List[StudentHomeworkCompletion],
)
async def get_child_homework_completions(
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """Return the linked child's homework completion rows."""
    child = await _get_child_profile(current_parent, db, child_id)

    rows = (await db.execute(
        select(HomeworkCompletion).where(
            HomeworkCompletion.student_id == child.user_id
        )
    )).scalars().all()
    return [
        StudentHomeworkCompletion(
            homework_id=r.homework_id,
            completed=r.completed,
            marked_at=r.marked_at,
        )
        for r in rows
    ]


# ─── Broadcasts ────────────────────────────────────────────────────────────────

@router.get("/broadcasts", response_model=List[BroadcastResponse])
async def get_parent_broadcasts(
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """List broadcast messages visible to this parent (all + child's grade)."""
    try:
        grade = (await _get_child_profile(current_parent, db, child_id)).grade
    except HTTPException:
        if child_id is not None:
            raise
        grade = None  # no linked child: the school-wide notices still apply

    from sqlalchemy import or_
    q = (
        select(Broadcast, User)
        .join(User, Broadcast.sender_id == User.id)
        .where(Broadcast.school_id == current_parent.school_id, since(Broadcast.created_at, await year_started_at(db, current_parent.school_id)))
    )
    if grade is not None:
        q = q.where(
            or_(
                Broadcast.target_type == "all",
                (Broadcast.target_type == "grade") & (Broadcast.target_grade == grade),
            )
        )
    else:
        q = q.where(Broadcast.target_type == "all")
    q = q.order_by(Broadcast.created_at.desc())

    rows = (await db.execute(q)).all()
    return [
        BroadcastResponse(
            id=b.id,
            sender_id=b.sender_id,
            sender_username=u.username,
            title=b.title,
            message=b.message,
            target_type=b.target_type,
            target_grade=b.target_grade,
            created_at=b.created_at,
        )
        for b, u in rows
    ]


# ─── Faculty ──────────────────────────────────────────────────────────────────

@router.get("/faculty")
async def get_faculty_for_parent(
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
):
    """Return all approved teachers with photo, subjects, and bio.
    Mirrors /api/student/faculty so the parent UI can use the same data shape."""
    from app.models.user import UserRole, TeacherProfile
    result = await db.execute(
        select(User, TeacherProfile)
        .outerjoin(TeacherProfile, TeacherProfile.user_id == User.id)
        .where(User.role == UserRole.teacher)
        .where(User.school_id == current_parent.school_id)
        .where(User.deleted_at == None)
        .where(User.is_approved == True)
        .where(User.is_active == True)
        .order_by(func.lower(User.username), User.username)
    )
    return [
        {
            "id": user.id,
            "username": user.username,
            "profile_pic_url": user.profile_pic_url,
            "subjects": profile.teachable_subjects if profile else [],
            "bio": profile.bio if profile else None,
        }
        for user, profile in result.all()
    ]


# ─── Dashboard Summary ─────────────────────────────────────────────────────────

@router.get("/dashboard-summary")
async def get_parent_dashboard_summary(
    date: Optional[str] = Query(None, description="YYYY-MM-DD, defaults to today"),
    db: AsyncSession = Depends(get_db),
    current_parent: User = Depends(get_current_parent),
    child_id: Optional[int] = _CHILD_ID,
):
    """
    Single aggregated endpoint for the parent dashboard.
    Returns child_timetable, broadcasts, homework, child_grades, child_tests,
    and child_fees — in one round trip.
    """
    from sqlalchemy import or_
    from sqlalchemy.orm import aliased as sa_aliased
    from app.core.cache import get_timetable_config_cached

    from app.routers.student import _tests_without_answers

    profile = await _get_child_profile(current_parent, db, child_id)
    today = parse_iso_date(date) if date else school_today()

    # Child's timetable for today
    config = await get_timetable_config_cached(db, profile.school_id)
    period_time_map: dict[int, tuple[str, str]] = {}
    if config and config.period_times:
        for pt in config.period_times:
            period_time_map[pt["period"]] = (pt["start"], pt["end"])

    TeacherAlias = sa_aliased(User, name="teacher_parent_alias")
    timetable_rows = (await db.execute(
        select(TimetableSlot, TeacherAlias.username)
        .outerjoin(TeacherAlias, slot_teacher_join(TimetableSlot, TeacherAlias, school_today()))
        .where(TimetableSlot.grade == profile.grade,
               TimetableSlot.school_id == profile.school_id,
               TimetableSlot.slot_date == today)
        .order_by(TimetableSlot.period_number)
    )).all()
    child_timetable = [
        TimetableSlotWithTeacherResponse(
            id=s.id, grade=s.grade, slot_date=str(s.slot_date),
            period_number=s.period_number, subject=s.subject,
            teacher_id=s.teacher_id if tu is not None else None, teacher_username=tu,
            start_time=str(s.start_time)[:5] if s.start_time else (period_time_map.get(s.period_number, (None, None))[0]),
            end_time=str(s.end_time)[:5] if s.end_time else (period_time_map.get(s.period_number, (None, None))[1]),
            is_holiday=s.is_holiday, comment=s.comment,
        )
        for s, tu in timetable_rows
    ]

    # Broadcasts visible to child's grade
    bc_rows = (await db.execute(
        select(Broadcast, User)
        .join(User, Broadcast.sender_id == User.id)
        .where(Broadcast.school_id == profile.school_id, since(Broadcast.created_at, await year_started_at(db, profile.school_id)))
        .where(or_(
            Broadcast.target_type == "all",
            (Broadcast.target_type == "grade") & (Broadcast.target_grade == profile.grade),
        ))
        .order_by(Broadcast.created_at.desc())
    )).all()
    broadcasts = [
        BroadcastResponse(
            id=b.id, sender_id=b.sender_id, sender_username=u.username,
            title=b.title, message=b.message, target_type=b.target_type,
            target_grade=b.target_grade, created_at=b.created_at,
        )
        for b, u in bc_rows
    ]

    # Child's homework ("no homework" markers are workflow-only)
    homework = (await db.execute(hide_untaken(
        select(Homework).where(
            Homework.grade == profile.grade,
            Homework.school_id == profile.school_id,
            since(Homework.created_at, await year_started_at(db, profile.school_id)),
            # Set after the child joined, as on the teacher's review roster
            # (see student.get_student_homework).
            Homework.created_at >= select(User.created_at)
                .where(User.id == profile.user_id).scalar_subquery(),
            Homework.is_no_homework == False,  # noqa: E712
        ),
        Homework.subject, profile.additional_subjects,
    ).order_by(Homework.created_at.desc()))).scalars().all()

    # Child's grades
    child_grades = (await db.execute(
        select(Grade).where(Grade.student_id == profile.user_id).order_by(Grade.created_at.desc())
    )).scalars().all()

    # Child's tests (published)
    child_tests = (await db.execute(
        select(Test)
        .where(Test.grade == profile.grade,
               Test.school_id == profile.school_id,
        since(Test.created_at, await year_started_at(db, profile.school_id)),
               Test.is_published == True)
        .order_by(Test.created_at.desc())
    )).scalars().all()

    # Child's fees (skip presigned URL resolution — dashboard only needs amounts)
    from app.models.academic_year import AcademicYear
    ay_result = await db.execute(select(AcademicYear).where(
        AcademicYear.is_current == True,
        AcademicYear.school_id == profile.school_id,
    ))
    current_ay = ay_result.scalar_one_or_none()
    if current_ay:
        academic_year = current_ay.year_label
    else:
        academic_year = make_year_label(school_year_start(school_today()))

    structure = (await db.execute(
        select(FeeStructure).where(
            FeeStructure.grade == profile.grade,
            FeeStructure.school_id == profile.school_id,
            FeeStructure.academic_year == academic_year,
        )
    )).scalar_one_or_none()
    if structure:
        base_amount = structure.base_amount
        economics_fee = computer_fee = ai_fee = 0.0
        for subj in (profile.additional_subjects or []):
            if subj == "economics":
                economics_fee = structure.economics_fee
            elif subj == "computer":
                computer_fee = structure.computer_fee
            elif subj == "ai":
                ai_fee = structure.ai_fee
        total_fee = base_amount + economics_fee + computer_fee + ai_fee
    else:
        base_amount = economics_fee = computer_fee = ai_fee = total_fee = 0.0

    payments = (await db.execute(
        select(FeePayment).where(FeePayment.student_id == profile.user_id).order_by(FeePayment.paid_at.desc())
    )).scalars().all()
    total_paid = round(sum(p.amount for p in payments), 2)
    child_fees = StudentFeeSummary(
        student_id=profile.user_id, academic_year=academic_year, grade=profile.grade,
        total_fee=total_fee, total_paid=total_paid, balance_due=balance_due(total_fee, total_paid),
        fee_set=structure is not None,
        base_amount=base_amount, economics_fee=economics_fee,
        computer_fee=computer_fee, ai_fee=ai_fee,
        payments=[FeePaymentResponse.model_validate(p) for p in payments],
        payment_options=[],  # Not needed on dashboard; use /fees for full detail
    )

    from app.routers.student import _attach_class_stats  # avoid a circular import

    return {
        "child_timetable": child_timetable,
        "broadcasts": broadcasts,
        "homework": [HomeworkResponse.model_validate(h) for h in homework],
        # With the missed flag (and class high/low), as on /child/grades.
        "child_grades": await _attach_class_stats(db, child_grades, profile.school_id),
        # Never the answer key (see get_child_tests).
        "child_tests": _tests_without_answers(child_tests),
        "child_fees": child_fees,
    }
