"""
Student router — all endpoints require student role.
"""

import hashlib
import random
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from app.core.paper_shuffle import ORDER_RULE, split_options
from app.core.cpu_pool import run_cpu
from app.core.math_answer import is_root_list, same_math
from app.core.quantity import clean, has_power_of_ten, same_quantity
from app.core.payment_details import payable
from app.core.numeric_answer import numeric_answer_is_correct
from app.core.fee_math import balance_due
from app.core.answer_text import key_alternatives, key_parts, normalize_answer, true_false_value
from app.core.mcq_key import resolve_mcq_key
from app.core.ranking import competition_rank
from app.core.optional_subjects import OPTIONAL_SUBJECTS, hide_untaken, takes_subject, takes_subject_clause
from app.core.database import get_db
from app.core.redis_client import redis_manager
from app.core.security import get_current_student
from app.core.upload_utils import reject_if_oversize, validate_and_strip_exif
from app.models.attendance import Attendance
from app.models.grade import GradeType, Grade
from app.models.test import Test, TestSubmission, TestType
from app.models.timetable import TimetableSlot
from app.models.user import StudentProfile, User
from app.schemas.attendance import AttendanceResponse, AttendanceSummary
from app.schemas.user import AdminMpinUpdate
from app.schemas.grade import GradeResponse
from app.core.grade_stats import class_extremes, percentage as _pct
from app.schemas.test import (
    TestAnswersSave,
    TestAttemptResponse,
    TestResponse,
    TestSubmissionCreate,
    TestSubmissionResponse,
)
from app.schemas.timetable import TimetableSlotWithTeacherResponse
from app.schemas.presentation import PresentationListItem
from app.schemas.homework import (
    HomeworkResponse,
    BroadcastResponse,
    StudentHomeworkCompletion,
)
from app.schemas.fees import StudentFeeSummary
from app.models.homework import Homework, HomeworkCompletion, Broadcast
from app.models.fees import FeeStructure, FeePayment, PaymentInfo
from app.schemas.fees import FeePaymentResponse, PaymentInfoResponse
from app.services import storage_service, xp_service
from app.services.realtime_service import publish_to_grade
from app.core.cache import (
    get_student_profile_cached,
    get_timetable_config_cached,
    get_current_academic_year_cached,
)
from app.core.academic_year import since, year_started_at
from app.core.holiday_attendance import not_on_holiday
from app.core.school_time import parse_iso_date, school_today
from app.core.slot_teacher import slot_teacher_join
from app.core.mpin_guard import mpin_matches
from app.core.attempt_policy import is_duplicate_start, resolve_attempt_action, is_missed


# How late a submit may arrive after the attempt's deadline and still have
# its answers scored (network delay on the app's auto-submit at 0:00).
SUBMIT_GRACE_SECONDS = 30

router = APIRouter()

# Maps the short code stored in StudentProfile.additional_subjects
# → the full subject name stored in Test.subject (from the teacher dropdown).
_OPTIONAL_SUBJECT_MAP = OPTIONAL_SUBJECTS


def _apply_subject_filter(query, profile):
    """Exclude tests whose subject is an optional subject the student hasn't opted for."""
    student_codes = set(profile.additional_subjects or [])
    excluded_names = {
        full_name
        for code, full_name in _OPTIONAL_SUBJECT_MAP.items()
        if code not in student_codes
    }
    if excluded_names:
        query = query.where(Test.subject.notin_(excluded_names))
    return query


# ─── Profile ───────────────────────────────────────────────────────────────────

@router.get("/profile")
async def get_my_profile(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Return the student's grade and linked parent username."""
    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    parent_username = None
    if profile.parent_user_id:
        pu = await db.execute(select(User).where(User.id == profile.parent_user_id))
        parent_user = pu.scalar_one_or_none()
        if parent_user:
            parent_username = parent_user.username

    return {
        "grade": profile.grade,
        "parent_username": parent_username,
    }


# ─── Attendance ────────────────────────────────────────────────────────────────

@router.get("/attendance", response_model=List[AttendanceResponse])
async def get_my_attendance(
    period: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Get the current student's own attendance records.

    Dedupes by (date, period) — past races can leave duplicate rows
    for the same slot. The latest row (highest id) wins so charts
    don't double-count a single class as both present and absent.
    """
    query = select(Attendance).where(
        Attendance.student_id == current_student.id,
        not_on_holiday(current_student.school_id),
    )
    if period:
        query = query.where(Attendance.period == period)
    result = await db.execute(query.order_by(Attendance.date.desc(), Attendance.period, Attendance.id))
    rows = result.scalars().all()
    canonical: dict[tuple, Attendance] = {}
    for r in rows:
        canonical[(r.date, r.period)] = r
    deduped = list(canonical.values())
    return deduped[skip : skip + limit]


@router.get("/attendance/summary", response_model=AttendanceSummary)
async def get_my_attendance_summary(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Get aggregated attendance statistics for the current student."""
    from app.models.attendance import AttendanceStatus

    result = await db.execute(
        select(
            func.count(Attendance.id).label("total"),
            func.sum(
                func.cast(Attendance.status == AttendanceStatus.present, type_=func.count(Attendance.id).type)
            ).label("present"),
        ).where(
            Attendance.student_id == current_student.id,
            # Last year's attendance must not set this year's percentage — the
            # same year cut-off tests, homework and broadcasts use.
            since(Attendance.created_at, await year_started_at(db, current_student.school_id)),
            not_on_holiday(current_student.school_id),
        )
    )
    row = result.one()
    total = row.total or 0
    present = row.present or 0
    absent = total - present
    percentage = round((present / total * 100) if total > 0 else 0.0, 2)

    return AttendanceSummary(
        student_id=current_student.id,
        total_classes=total,
        present_count=present,
        absent_count=absent,
        attendance_percentage=percentage,
    )


@router.get("/attendance/class-leaderboard")
async def get_class_attendance_leaderboard(
    limit: int = Query(7, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Return top students in the same grade ranked by overall attendance %."""
    from app.models.attendance import AttendanceStatus

    # Get current student's grade
    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        return []

    # Get all student user_ids in the same grade *and same school*
    # Live accounts only: a year close removes students but keeps their
    # profiles, and last year's class stayed on this year's board.
    classmates_result = await db.execute(
        select(StudentProfile.user_id)
        .join(User, User.id == StudentProfile.user_id)
        .where(
            StudentProfile.grade == profile.grade,
            StudentProfile.school_id == current_student.school_id,
            User.deleted_at.is_(None),
            User.is_active == True,  # noqa: E712
        )
    )
    classmate_ids = [row[0] for row in classmates_result.all()]
    if not classmate_ids:
        return []

    # Aggregate attendance per student
    agg = await db.execute(
        select(
            Attendance.student_id,
            func.count(Attendance.id).label("total"),
            func.sum(
                case((Attendance.status == AttendanceStatus.present, 1), else_=0)
            ).label("present"),
        )
        .where(
            Attendance.student_id.in_(classmate_ids),
            # Scoped to the current year, like the student's own summary: after
            # a close, last year's class must not carry its percentage over.
            since(Attendance.created_at, await year_started_at(db, current_student.school_id)),
            not_on_holiday(current_student.school_id),
        )
        .group_by(Attendance.student_id)
    )
    rows = agg.all()

    # Build percentage map
    pct_map: dict[int, float] = {}
    for row in rows:
        total_r = row.total or 0
        present_r = row.present or 0
        pct_map[row.student_id] = round((present_r / total_r * 100) if total_r > 0 else 0.0, 1)

    # Fetch usernames + profile pic for everyone with records: ties are
    # broken by name, so the cut-off can't be taken before the names are known.
    users_result = await db.execute(
        select(User.id, User.username, User.profile_pic_url)
        .where(User.id.in_(list(pct_map)))
    )
    user_map = {row[0]: {"username": row[1], "profile_pic_url": row[2]} for row in users_result.all()}

    # Competition ranks: students on the same percentage share a rank, listed
    # by name. Ranking by position gave every 100% student a different rank,
    # in whatever order the database grouped them — it could change between
    # refreshes.
    ranked = competition_rank(
        [sid for sid in pct_map if sid in user_map],
        score=lambda sid: pct_map[sid],
        name=lambda sid: user_map[sid]["username"],
    )[:limit]

    leaderboard = []
    for rank, sid in ranked:
        leaderboard.append({
            "rank": rank,
            "student_id": sid,
            "username": user_map[sid]["username"],
            "profile_pic_url": user_map[sid]["profile_pic_url"],
            "attendance_percentage": pct_map[sid],
            "is_me": sid == current_student.id,
        })

    return leaderboard


# ─── Presentation progress (this student's grade) ──────────────────────────────

@router.get("/presentations", response_model=List[PresentationListItem])
async def get_my_presentations(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
) -> List[PresentationListItem]:
    """In-progress presentation decks for the student's own grade, so the
    student sees which chapter each teacher is on. Grade-scoped, read-only —
    the teacher/admin dashboard list is school-wide; this is just this class."""
    from app.routers.presentations import in_progress_presentation_items

    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        return []
    items = await in_progress_presentation_items(
        db, school_id=current_student.school_id, grade=profile.grade
    )
    # Not an optional subject the student didn't choose (QA 2026-12-16).
    return [i for i in items if takes_subject(profile.additional_subjects, i.subject)]


# ─── Faculty ──────────────────────────────────────────────────────────────────

@router.get("/faculty")
async def get_faculty(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Return all approved teachers with their photo, subjects, and bio."""
    from app.models.user import UserRole, TeacherProfile
    result = await db.execute(
        select(User, TeacherProfile)
        .outerjoin(TeacherProfile, TeacherProfile.user_id == User.id)
        .where(User.role == UserRole.teacher)
        .where(User.school_id == current_student.school_id)
        .where(User.deleted_at == None)
        .where(User.is_approved == True)
        .where(User.is_active == True)
        .order_by(func.lower(User.username), User.username)
    )
    rows = result.all()
    return [
        {
            "id": user.id,
            "username": user.username,
            "profile_pic_url": user.profile_pic_url,
            "subjects": profile.teachable_subjects if profile else [],
            "bio": profile.bio if profile else None,
        }
        for user, profile in rows
    ]


# ─── Timetable ─────────────────────────────────────────────────────────────────

@router.get("/timetable", response_model=List[TimetableSlotWithTeacherResponse])
async def get_my_timetable(
    date: str = Query(...),  # YYYY-MM-DD
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Get the timetable for the student's grade on a specific date."""
    slot_date = parse_iso_date(date)

    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    config = await get_timetable_config_cached(db, current_student.school_id)
    period_time_map: dict[int, tuple[str, str]] = {}
    if config and config.period_times:
        for pt in config.period_times:
            period_time_map[pt["period"]] = (pt["start"], pt["end"])

    TeacherUser = aliased(User, name="teacher")
    rows = (await db.execute(
        select(TimetableSlot, TeacherUser.username)
        .outerjoin(TeacherUser, slot_teacher_join(TimetableSlot, TeacherUser, school_today()))
        .where(
            TimetableSlot.grade == profile.grade,
            TimetableSlot.school_id == current_student.school_id,
            TimetableSlot.slot_date == slot_date,
        )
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

async def _attach_class_stats(db, grades, school_id):
    """Return GradeResponses with real class high/low for test-linked grades.

    For every grade that came from a test, the high/low is taken across all of
    that test's grades in the school; grades with no test_id get null (#19).
    """
    responses = [GradeResponse.model_validate(g) for g in grades]
    test_ids = {g.test_id for g in grades if g.test_id is not None}
    if not test_ids:
        return responses
    rows = (await db.execute(
        select(
            Grade.test_id, Grade.student_id, Grade.marks_obtained, Grade.max_marks,
            TestSubmission.auto_submitted, TestSubmission.started_at,
            TestSubmission.attempt_expires_at,
        )
        .outerjoin(TestSubmission, and_(
            TestSubmission.test_id == Grade.test_id,
            TestSubmission.student_id == Grade.student_id,
        ))
        .where(
            Grade.test_id.in_(test_ids),
            Grade.school_id == school_id,
        )
    )).all()
    # Students who never opened the test (zeroed by the expiry sweep) are left
    # out of the class high/low: counting them made "class low" 0% on every
    # online test anyone skipped, even for a student who scored 9/10.
    missed = {
        (tid, sid) for tid, sid, _mo, _mm, auto, started, expires in rows
        if is_missed(auto_submitted=auto, started_at=started, attempt_expires_at=expires)
    }
    extremes = class_extremes(
        (tid, _pct(mo, mm)) for tid, sid, mo, mm, *_ in rows
        if (tid, sid) not in missed
    )
    for resp, g in zip(responses, grades):
        if g.test_id in extremes:
            resp.class_high, resp.class_low = extremes[g.test_id]
        resp.missed = (g.test_id, g.student_id) in missed
    return responses


@router.get("/grades", response_model=List[GradeResponse])
async def get_my_grades(
    subject: Optional[str] = Query(None),
    # The enum, not a str: GradeType("bogus") used to raise inside the handler
    # and come back as a 500; FastAPI now answers 422.
    grade_type: Optional[GradeType] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Get the current student's grades, optionally filtered by subject and/or grade_type."""
    query = select(Grade).where(Grade.student_id == current_student.id)
    if subject:
        query = query.where(Grade.subject == subject)
    if grade_type:
        query = query.where(Grade.grade_type == grade_type)
    result = await db.execute(query.order_by(Grade.created_at.desc(), Grade.id.desc()).offset(skip).limit(limit))
    grades = result.scalars().all()
    return await _attach_class_stats(db, grades, current_student.school_id)


# ─── Tests ─────────────────────────────────────────────────────────────────────


def _mcq_answer_is_correct(
    question: Dict[str, Any], displayed_letter: str, correct_answer: str,
    *, student_id: int, test_id: int,
) -> bool:
    """True if the student's tapped option is correct, accounting for the
    per-student option shuffle applied at display time. `displayed_letter` is
    the A/B/C... the student saw; we reconstruct the same shuffle to map it
    back to the original option, then compare against the answer key (which may
    be a letter or the option text)."""
    if not displayed_letter:
        return False
    original = question.get("options")
    if not isinstance(original, dict) or not original:
        # No options to remap — fall back to a direct comparison.
        return displayed_letter == correct_answer
    order = _mcq_display_order(
        question.get("id"), list(original.keys()),
        student_id=student_id, test_id=test_id, question=question,
    )
    idx = ord(displayed_letter.upper()[:1]) - 65
    if not (0 <= idx < len(order)):
        return False
    return resolve_mcq_key(original, correct_answer) == order[idx]


def _grade_submission(
    test: Test, answers: dict, *, student_id: int, test_id: int
) -> float:
    """Auto-grade the answers against the test's question key.

    Pure function — does not touch the DB. Used both at /submit time and when
    an in-progress attempt is finalized lazily after its deadline passes.
    `student_id`/`test_id` are needed to reconstruct the per-student MCQ option
    shuffle that was applied when the questions were served.
    """
    results = _question_results(test, answers, student_id=student_id, test_id=test_id)
    return sum(
        q.get("marks", 1) for q in (test.questions or [])
        if results.get(str(q.get("id")))
    ) + 0.0


def _singular(word: str) -> str:
    """A plain English plural's singular, for short-answer keyword matching:
    "chloroplasts" -> "chloroplast", "boxes" -> "box". Short words, "-ss"
    ("glass") and non-Latin words are left as they are."""
    if len(word) <= 3 or not word.isascii() or word.endswith("ss"):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "sses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("us", "is")):
        return word[:-1]
    return word


def _same_answer(student: str, part: str) -> Optional[bool]:
    verdict = same_quantity(student, part)
    return same_math(student, part) if verdict is None else verdict


def _quantity_verdict(q_type: str, student: str, key: str) -> Optional[bool]:
    """Marks by number and unit (core/quantity): None leaves it to the word
    rules, as does a wrong match when the key also lists an answer in words."""
    if not student or not key:
        return None
    if student == key:
        return True
    # Two roots, "x = 2 or x = 3", need both; "x = 2" alone was full marks.
    parts = [key] if is_root_list(key) else key_parts(key)
    found = [_same_answer(student, part) for part in parts]
    if True in found:
        return True
    if None in found or not found:
        return None
    # Numerical questions ignore units; only a power of ten is stricter.
    if q_type == "numerical" and not (
            has_power_of_ten(key) or has_power_of_ten(student) or re.search(r"[<>≤≥√]", key)):
        return None
    return False


# Counting words and ordinals, so "Newton's first law" isn't half of "Newton's
# second law" (QA 2026-12-21). "1st", "2nd" are read by their digits.
_NUMBER_WORDS = {
    w: str(n) for n, group in enumerate([
        (), ("one", "first", "i"), ("two", "second", "ii"), ("three", "third", "iii"),
        ("four", "fourth", "iv"), ("five", "fifth"), ("six", "sixth"),
        ("seven", "seventh"), ("eight", "eighth"), ("nine", "ninth"),
        ("ten", "tenth"), ("eleven", "eleventh"), ("twelve", "twelfth"),
    ]) for w in group
}


def _numbers_in(text: str) -> Counter:
    """Each number and how often: "Fifth Five Year Plan" holds 5 twice, so
    "sixth five year plan" (6 and 5) is another plan."""
    text = clean(text)
    found = Counter(re.findall(r"\d+(?:\.\d+)?", text))
    found.update(_NUMBER_WORDS[w] for w in re.findall(r"[a-z]+", text)
                 # A lone "i" is the pronoun; "Part II" still counts.
                 if w in _NUMBER_WORDS and w != "i")
    return found


def _other_number(student: str, key: str) -> bool:
    """"Article 14" for "Article 21", "26 January 1947" for "26 January 1950",
    "first law" for "second law": the words match, but one of the key's
    numbers is replaced by another."""
    want, got = _numbers_in(key), _numbers_in(student)
    return bool(want - got and got - want)


def _question_results(
    test: Test, answers: dict, *, student_id: int, test_id: int
) -> dict[str, bool]:
    """Right or wrong for each question id, by the rules that set the score.
    The review sends these so the app's ticks match the mark (2026-12-13)."""
    results: dict[str, bool] = {}
    questions = test.questions or []
    for question in questions:
        q_id = str(question.get("id"))
        correct_answer = str(question.get("answer", "")).strip().lower()
        student_answer = str((answers or {}).get(q_id, "")).strip().lower()
        q_type = question.get("type", "").lower()
        results[q_id] = False

        if q_type == "mcq":
            if _mcq_answer_is_correct(
                question, student_answer, correct_answer,
                student_id=student_id, test_id=test_id,
            ):
                results[q_id] = True
        elif q_type == "true_false" and true_false_value(correct_answer) is not None:
            results[q_id] = true_false_value(student_answer) == true_false_value(correct_answer)
        elif q_type in ("fill_blank", "vsa", "numerical") and (
                verdict := _quantity_verdict(q_type, student_answer, correct_answer)) is not None:
            results[q_id] = verdict
        elif q_type in ("true_false", "fill_blank"):
            typed = normalize_answer(student_answer)
            if typed and typed in key_alternatives(correct_answer):
                results[q_id] = True
        elif q_type == "numerical" and numeric_answer_is_correct(
                student_answer, correct_answer) is not None:
            if numeric_answer_is_correct(student_answer, correct_answer):
                results[q_id] = True
        elif q_type in ("vsa", "numerical"):
            if student_answer and correct_answer:
                stop_words = {"the", "a", "an", "is", "are", "was", "were",
                              "of", "in", "on", "at", "to", "for", "it", "its",
                              # Hindi fillers, as for English (QA 2026-12-16):
                              # "का" alone matched half of a key like "जल का".
                              "का", "की", "के", "है", "हैं", "था", "थे", "थी",
                              "में", "से", "को", "पर", "और", "एक", "यह", "वह"}
                # Singular and plural count alike ("chloroplast" for a key of
                # "chloroplasts" scored 0; QA 2026-12-16).
                def words(text):
                    return {_singular(w) for w in normalize_answer(text).split()} - stop_words
                correct_words, student_words = words(correct_answer), words(student_answer)
                # A pasted list of a chapter's keywords matched half of any
                # key, so one dump scored every short answer (QA 2026-12-13).
                # A real answer may run to three times the key's words, or six
                # more; past that it isn't marked right automatically.
                too_long = len(student_words) > max(3 * len(correct_words), len(correct_words) + 6)
                if correct_words and not too_long:
                    # Half the words of any one accepted answer.
                    for part in key_parts(correct_answer):
                        want = words(part)
                        if _same_answer(student_answer, part) is False:
                            continue
                        if (want and len(want & student_words) / len(want) >= 0.5
                                and not _other_number(student_answer, part)):
                            results[q_id] = True
    return results


async def _expected_takers(db: AsyncSession, test: Test) -> set[int]:
    """The students who could have taken `test`: live and approved, in its
    grade and school, with an account that existed before it closed.

    Every student profile in the grade used to count. After a year close that
    gave this year's students a zero for last year's tests, gave last year's
    removed students one too, and kept such a test from ever being "fully
    graded".
    """
    query = (
        select(User.id)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .where(
            StudentProfile.grade == test.grade,
            StudentProfile.school_id == test.school_id,
            User.deleted_at.is_(None),
            User.is_active == True,  # noqa: E712
            User.is_approved == True,  # noqa: E712
        )
    )
    if test.expires_at is not None:
        query = query.where(User.created_at <= test.expires_at)
    # An optional-subject test only counts for students who chose the subject.
    opted = takes_subject_clause(StudentProfile.additional_subjects, test.subject)
    if opted is not None:
        query = query.where(opted)
    return {row[0] for row in (await db.execute(query)).all()}


async def _finalize_submission(
    submission: TestSubmission,
    test: Test,
    db: AsyncSession,
    *,
    auto_submitted: bool,
    finalized_at: Optional[datetime] = None,
    forfeit: bool = False,
    answers: Optional[dict] = None,
) -> bool:
    """Score, persist, and broadcast the finalization of a TestSubmission.

    Idempotent: if the submission is already finalized this is a no-op. Used
    by /submit (manual finalization) and by the lazy expiry sweep.

    `forfeit=True` forces score=0 regardless of saved answers. No longer used
    by the exit paths (back/app-close auto-submit the saved answers now); kept
    only for the never-attempted 48h sweep, which materializes a genuine 0.

    `answers`, when given, replace the saved ones as part of finalizing.

    Returns False when the attempt was already finalized — including by a
    request running at the same moment.
    """
    if submission.is_finalized:
        return False

    from app.models.grade import Grade, GradeType

    if answers is None:
        answers = submission.answers
    score = 0.0 if forfeit else _grade_submission(
        test, answers or {},
        student_id=submission.student_id, test_id=test.id,
    )

    # Compare-and-set. Two requests can both have read the attempt as open — a
    # double tap, the timer's auto-submit against the Submit button, the expiry
    # sweep a list request runs — and each used to write a Grade. Only the
    # UPDATE that still finds the row open wins; the other waits on the row
    # lock, then matches nothing and leaves.
    won = (await db.execute(
        update(TestSubmission)
        .where(TestSubmission.id == submission.id, TestSubmission.is_finalized.is_(False))
        .values(
            answers=answers,
            score=score,
            auto_submitted=auto_submitted,
            is_finalized=True,
            submitted_at=finalized_at or datetime.now(timezone.utc),
        )
        .returning(TestSubmission.id)
        .execution_options(synchronize_session=False)
    )).scalar_one_or_none()
    if won is None:
        await db.commit()
        await db.refresh(submission)
        return False

    db.add(
        Grade(
            student_id=submission.student_id,
            teacher_id=test.teacher_id,
            subject=test.subject,
            chapter=f"Test: {test.title}",
            test_id=test.id,
            marks_obtained=score,
            max_marks=test.total_marks,
            grade_type=GradeType.online,
            school_id=test.school_id,
        )
    )
    await db.commit()
    await db.refresh(submission)

    # Award test XP based on percentage. Idempotent on test_id so a regrade
    # won't double-award. Forfeited (score=0) attempts skip XP entirely.
    if not forfeit and test.total_marks > 0:
        pct = (score / test.total_marks) * 100
        amount, reason = xp_service.xp_for_test_score(pct)
        if amount > 0:
            await xp_service.award_xp(
                db,
                student_id=submission.student_id,
                reason=reason,
                amount=amount,
                reference_id=f"test:{test.id}",
                description=(
                    f"{test.subject} test '{test.title}' — {pct:.0f}% "
                    f"({score}/{test.total_marks})"
                ),
            )

    # Mark the test fully graded once every student who could take it has.
    expected = await _expected_takers(db, test)
    finalized_ids = {row[0] for row in (await db.execute(
        select(TestSubmission.student_id).where(
            TestSubmission.test_id == test.id,
            TestSubmission.is_finalized == True,  # noqa: E712
        )
    )).all()}
    if expected and expected <= finalized_ids:
        test.is_graded = True
        await db.commit()
        # Same event the teacher-side grading path emits, to the same people:
        # the test's grade (students and parents) and staff.
        await publish_to_grade(
            db,
            school_id=test.school_id,
            grade=test.grade,
            include_staff=True,
            payload={"event": "test_completed", "test_id": test.id},
        )

    await redis_manager.publish({
        "target_type": "user",
        "user_id": test.teacher_id,
        "payload": {
            "event": "test_submitted",
            "test_id": test.id,
            "student_id": submission.student_id,
            "score": score,
            "total_marks": test.total_marks,
        },
    })
    await redis_manager.publish({
        "target_type": "user",
        "user_id": submission.student_id,
        "payload": {
            "event": "grade_added",
            "subject": test.subject,
            "marks_obtained": score,
            "max_marks": test.total_marks,
        },
    })

    profile_result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == submission.student_id)
    )
    student_profile = profile_result.scalar_one_or_none()
    if student_profile and student_profile.parent_user_id:
        await redis_manager.publish({
            "target_type": "user",
            "user_id": student_profile.parent_user_id,
            "payload": {
                "event": "child_grade_added",
                "subject": test.subject,
                "marks_obtained": score,
                "max_marks": test.total_marks,
            },
        })

    return True


async def _sweep_expired_attempts_for_student(
    student_id: int, db: AsyncSession
) -> None:
    """Finalize any unfinalized attempts for this student whose deadline passed.

    Cheap lazy sweep run from any student-facing endpoint that should reflect
    a "you walked away from the app" auto-submission. Computes the score from
    whatever answers were saved (zero if none), marks auto_submitted=True,
    and stamps submitted_at with the actual deadline.
    """
    now = datetime.now(timezone.utc)
    rows = await db.execute(
        select(TestSubmission).where(
            TestSubmission.student_id == student_id,
            TestSubmission.is_finalized == False,  # noqa: E712
            TestSubmission.attempt_expires_at != None,  # noqa: E711
            TestSubmission.attempt_expires_at <= now,
        )
    )
    expired = list(rows.scalars().all())
    if not expired:
        return

    test_ids = {s.test_id for s in expired}
    test_rows = await db.execute(select(Test).where(Test.id.in_(test_ids)))
    tests_by_id = {t.id: t for t in test_rows.scalars().all()}
    for sub in expired:
        test = tests_by_id.get(sub.test_id)
        if test is None:
            continue
        await _finalize_submission(
            sub,
            test,
            db,
            auto_submitted=True,
            finalized_at=sub.attempt_expires_at,
        )


async def _sweep_missed_tests_for_grade(
    grade: int, school_id: int, db: AsyncSession
) -> None:
    """Materialise score=0 results for students who never took an online test
    whose 48h window has now closed — so the grade reflects to the student and
    their parent like any other test.

    For each published online test in this grade whose `expires_at` has passed
    and that isn't fully graded yet:
      1. finalise any in-progress (started-but-unfinalised) attempts that ran
         out of time, grading whatever was saved;
      2. create a finalised score=0 submission for every student who could
         have taken it (`_expected_takers`) and has no submission at all.

    Once every student has a finalised row, `_finalize_submission` flips the
    test's `is_graded` flag, so this is a one-shot per test (cheap thereafter).
    """
    now = datetime.now(timezone.utc)
    tests = (await db.execute(
        select(Test).where(
            Test.grade == grade,
            Test.school_id == school_id,
            Test.test_type == TestType.online,
            Test.is_published == True,          # noqa: E712
            Test.is_graded == False,            # noqa: E712
            Test.expires_at != None,            # noqa: E711
            Test.expires_at <= now,
        )
    )).scalars().all()
    if not tests:
        return

    for test in tests:
        student_ids = await _expected_takers(db, test)
        subs = (await db.execute(
            select(TestSubmission).where(TestSubmission.test_id == test.id)
        )).scalars().all()
        submitted_ids = {s.student_id for s in subs}

        # 1. Finalise expired in-progress attempts (grade saved answers).
        for sub in subs:
            if not sub.is_finalized:
                await _finalize_submission(
                    sub, test, db,
                    auto_submitted=True,
                    finalized_at=sub.attempt_expires_at or test.expires_at,
                )

        # 2. Zero-out students who never opened it.
        for student_id in student_ids - submitted_ids:
            missed = TestSubmission(
                test_id=test.id,
                student_id=student_id,
                answers={},
                score=None,
                started_at=test.expires_at,
                attempt_expires_at=test.expires_at,
                is_finalized=False,
                auto_submitted=True,
                school_id=test.school_id,
            )
            db.add(missed)
            await db.flush()
            await _finalize_submission(
                missed, test, db,
                auto_submitted=True,
                finalized_at=test.expires_at,
                forfeit=True,
            )


async def _ensure_test_in_student_grade(
    test: Test, student_id: int, db: AsyncSession
) -> None:
    # Defend against cross-grade / cross-school IDOR: returns 404 (not 403) so
    # out-of-grade or other-school test IDs are indistinguishable from
    # non-existent ones.
    profile = await get_student_profile_cached(student_id, db)
    if (profile is None
            or profile.grade != test.grade
            or profile.school_id != test.school_id
            or not takes_subject(profile.additional_subjects, test.subject)):
        raise HTTPException(status_code=404, detail="Test not found.")
    # Last year's tests belong to last year's class. The lists already hide
    # them, but a test id still opened: after Close Year a new student could
    # start a quiz published to the old class and score it into this year
    # (QA 2026-12-12).
    started = await year_started_at(db, test.school_id)
    created = test.created_at
    if created is not None and created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if started is not None and started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    if started is not None and created is not None and created < started:
        raise HTTPException(status_code=404, detail="Test not found.")


def _strip_answer_key(questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return a copy of the questions with the answer key removed, so the
    client never receives the correct answers while the attempt is live.
    Grading happens server-side against the stored Test.questions."""
    cleaned: List[Dict[str, Any]] = []
    for q in questions or []:
        c = dict(q)
        c.pop("answer", None)
        cleaned.append(c)
    return cleaned


def _tests_without_answers(tests: List[Test]) -> List[TestResponse]:
    """Serialise tests for a student- or parent-facing list.

    Lists show only how many questions there are; the attempt screen pulls them
    from /start. They used to carry every question (without answers), so a
    student could read the whole paper before starting the timer, and the
    storage paths of the question paper and its answer key."""
    out: List[TestResponse] = []
    for t in tests:
        resp = TestResponse.model_validate(t)
        if resp.questions:
            resp.questions = [{"id": q.get("id")} for q in resp.questions]
        resp.source_file_url = None
        resp.answer_key_url = None
        out.append(resp)
    return out


def _seed_int(*parts: object) -> int:
    """Stable cross-process integer seed derived from the given parts."""
    raw = ":".join(str(p) for p in parts).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:8], "big")


def _mcq_display_order(
    q_id: object, original_keys: List[str], *, student_id: int, test_id: int,
    question: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Deterministic per-(student, test, question) ordering of an MCQ's option
    keys. The SAME function is used at display time (to relabel the shuffled
    options A, B, C... in this order) and at grading time (to map the letter the
    student tapped back to the original option), so option shuffling never
    desyncs from scoring. Pass `question` from both: one marked with
    ORDER_RULE keeps "all of the above" last."""
    keys, last = list(original_keys), []
    if question and question.get(ORDER_RULE):
        keys, last = split_options(question["options"], int(question[ORDER_RULE]))
    random.Random(_seed_int(student_id, test_id, q_id, "opts")).shuffle(keys)
    return keys + last


def _personalize_questions(
    questions: List[Dict[str, Any]], *, student_id: int, test_id: int
) -> List[Dict[str, Any]]:
    """Build the per-student question payload for an attempt:
      - strip the answer key (grading is server-side);
      - shuffle each MCQ's options into fresh A/B/C/... labels so neighbours
        can't copy "the answer is C";
      - shuffle the question order so they can't copy by position.
    All shuffles are deterministic on (student, test[, question]) so they're
    stable across resume/autosave, and each question keeps its `id` so grading
    is unaffected."""
    prepared: List[Dict[str, Any]] = []
    for q in questions or []:
        c = dict(q)
        c.pop("answer", None)
        # Lower-cased like the marker: older generated tests may say "MCQ",
        # and options shown unshuffled were then marked as if shuffled, so
        # most right answers scored 0 (QA 2026-12-13).
        if (str(c.get("type") or "").lower() == "mcq"
                and isinstance(c.get("options"), dict) and c["options"]):
            original = c["options"]
            order = _mcq_display_order(
                c.get("id"), list(original.keys()),
                student_id=student_id, test_id=test_id, question=c,
            )
            c["options"] = {
                chr(65 + i): original[k] for i, k in enumerate(order)
            }
        prepared.append(c)

    random.Random(_seed_int(student_id, test_id)).shuffle(prepared)
    return prepared


def _personalize_questions_for_review(
    questions: List[Dict[str, Any]], *, student_id: int, test_id: int
) -> List[Dict[str, Any]]:
    """Build the per-student review payload. Applies the SAME per-question MCQ
    option shuffle the student saw during the attempt, and remaps the answer key
    onto the displayed A/B/C/... labels so it lines up with the stored answers
    (which are the displayed letters the student tapped).

    Unlike `_personalize_questions`, the answer is kept (review is only served
    after the attempt is finalized) and question order is preserved — answers are
    keyed by question id, so order is irrelevant to the review display."""
    prepared: List[Dict[str, Any]] = []
    for q in questions or []:
        c = dict(q)
        # Lower-cased like the marker: older generated tests may say "MCQ",
        # and options shown unshuffled were then marked as if shuffled, so
        # most right answers scored 0 (QA 2026-12-13).
        if (str(c.get("type") or "").lower() == "mcq"
                and isinstance(c.get("options"), dict) and c["options"]):
            original = c["options"]
            order = _mcq_display_order(
                c.get("id"), list(original.keys()),
                student_id=student_id, test_id=test_id, question=c,
            )
            c["options"] = {
                chr(65 + i): original[k] for i, k in enumerate(order)
            }
            correct_key = resolve_mcq_key(original, c.get("answer", ""))
            if correct_key is not None and correct_key in order:
                c["answer"] = chr(65 + order.index(correct_key))
        prepared.append(c)
    return prepared


def _attempt_response(
    submission: TestSubmission, test: Test, *, now: datetime
) -> TestAttemptResponse:
    deadline = submission.attempt_expires_at or test.expires_at or now
    remaining = max(0, int((deadline - now).total_seconds()))
    questions = _personalize_questions(
        test.questions or [],
        student_id=submission.student_id,
        test_id=test.id,
    )
    return TestAttemptResponse(
        submission_id=submission.id,
        test_id=test.id,
        title=test.title,
        subject=test.subject,
        total_marks=test.total_marks,
        time_limit_minutes=test.time_limit_minutes,
        questions=questions,
        saved_answers=submission.answers or {},
        started_at=submission.started_at or now,
        attempt_expires_at=deadline,
        remaining_seconds=remaining,
        is_finalized=submission.is_finalized,
        score=submission.score,
        auto_submitted=submission.auto_submitted,
    )


@router.get("/tests/pending", response_model=List[TestResponse])
async def get_pending_tests(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """
    Get all online tests available to the student that:
    - Are published
    - Have not expired
    - Have not been finalized by this student yet (in-progress attempts still
      appear so the student can resume them)
    """
    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    # Auto-grade anything whose deadline passed while the app was closed.
    await _sweep_expired_attempts_for_student(current_student.id, db)
    # Zero-out any tests whose 48h window closed without this student (or
    # classmates) taking them, so missed tests show up as graded 0.
    await _sweep_missed_tests_for_grade(profile.grade, current_student.school_id, db)

    now = datetime.now(timezone.utc)

    finalized_result = await db.execute(
        select(TestSubmission.test_id).where(
            TestSubmission.student_id == current_student.id,
            TestSubmission.is_finalized == True,  # noqa: E712
        )
    )
    finalized_ids = {row[0] for row in finalized_result.all()}

    query = (
        select(Test)
        .where(
            Test.grade == profile.grade,
            Test.school_id == current_student.school_id,
        since(Test.created_at, await year_started_at(db, current_student.school_id)),
            Test.is_published == True,
            Test.test_type == "online",
            Test.expires_at > now,
        )
    )
    if finalized_ids:
        query = query.where(Test.id.notin_(finalized_ids))
    query = _apply_subject_filter(query, profile)

    result = await db.execute(query.order_by(Test.created_at.desc()))
    return _tests_without_answers(result.scalars().all())


@router.get("/tests/offline", response_model=List[TestResponse])
async def get_offline_tests(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Get all offline tests for the student's grade (view-only)."""
    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    query = (
        select(Test)
        .where(Test.grade == profile.grade,
               Test.school_id == current_student.school_id,
        since(Test.created_at, await year_started_at(db, current_student.school_id)),
               Test.test_type == TestType.offline,
               Test.is_published == True)
    )
    query = _apply_subject_filter(query, profile)
    result = await db.execute(query.order_by(Test.created_at.desc()))
    return _tests_without_answers(result.scalars().all())


@router.get("/tests/completed", response_model=List[TestResponse])
async def get_completed_tests(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Get online tests the student has already finalized."""
    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    await _sweep_expired_attempts_for_student(current_student.id, db)
    await _sweep_missed_tests_for_grade(profile.grade, current_student.school_id, db)

    finalized_result = await db.execute(
        select(TestSubmission.test_id).where(
            TestSubmission.student_id == current_student.id,
            TestSubmission.is_finalized == True,  # noqa: E712
        )
    )
    finalized_ids = [row[0] for row in finalized_result.all()]
    if not finalized_ids:
        return []

    result = await db.execute(
        select(Test)
        .where(Test.id.in_(finalized_ids), Test.test_type == TestType.online)
        .order_by(Test.created_at.desc())
    )
    # Without the key: the test may still be open for classmates. The review
    # endpoint shows it once the test has closed.
    return _tests_without_answers(result.scalars().all())


@router.post("/tests/{test_id}/start", response_model=TestAttemptResponse)
async def start_test_attempt(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """
    Start the student's *one and only* attempt at an online test.

    Strict single-attempt policy:
      - First call: creates a TestSubmission and stamps attempt_expires_at.
      - Second call when an in-progress row exists: auto-submits the saved
        answers (auto_submitted=True) and finalizes. The student left the
        test screen and came back; under the policy that any exit ends the
        attempt, we do not allow resume — but they keep credit for whatever
        they had answered so far.
      - Submission already finalized: returns the finalized response so
        the client can show the result.
    """
    # FOR SHARE: holds off a question edit (FOR UPDATE, teacher.py) until
    # this attempt is saved, so the edit then sees it and refuses.
    test_result = await db.execute(
        select(Test).where(Test.id == test_id).with_for_update(read=True))
    test = test_result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found.")
    await _ensure_test_in_student_grade(test, current_student.id, db)
    if test.test_type != TestType.online:
        raise HTTPException(status_code=400, detail="Only online tests can be attempted.")
    if not test.is_published:
        raise HTTPException(status_code=400, detail="Test is not published.")

    now = datetime.now(timezone.utc)
    window_expired = bool(test.expires_at and test.expires_at < now)

    sub_result = await db.execute(
        select(TestSubmission).where(
            TestSubmission.test_id == test_id,
            TestSubmission.student_id == current_student.id,
        )
    )
    submission = sub_result.scalar_one_or_none()

    # An in-progress attempt is finalized (its saved answers graded) even if
    # the window has since closed; only a student who never started is blocked
    # by the window. See app.core.attempt_policy.
    action = resolve_attempt_action(
        has_submission=submission is not None,
        is_finalized=bool(submission and submission.is_finalized),
        window_expired=window_expired,
    )
    if action == "expired":
        raise HTTPException(status_code=410, detail="Test submission window has expired.")

    if action == "create":
        # First attempt — lock the student in.
        time_limit = test.time_limit_minutes
        if time_limit and time_limit > 0:
            attempt_deadline = now + timedelta(minutes=time_limit)
            if test.expires_at and attempt_deadline > test.expires_at:
                attempt_deadline = test.expires_at
        else:
            attempt_deadline = test.expires_at or (now + timedelta(days=3))

        submission = TestSubmission(
            test_id=test_id,
            student_id=current_student.id,
            answers={},
            score=None,
            started_at=now,
            attempt_expires_at=attempt_deadline,
            is_finalized=False,
            auto_submitted=False,
            school_id=test.school_id,
        )
        db.add(submission)
        await db.commit()
        await db.refresh(submission)
        return _attempt_response(submission, test, now=now)

    # Submission exists. Per the strict single-attempt policy, the only
    # legitimate second call is to read a finalized result. Anything else
    # means the student left the test screen and came back — auto-submit
    # whatever answers were saved (graded normally, not zeroed).
    if not submission.is_finalized:
        started = submission.started_at
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if started is not None and is_duplicate_start(
            seconds_since_start=(now - started).total_seconds(),
            has_saved_answers=bool(submission.answers),
        ):
            # The same Start arriving twice — hand back the live attempt.
            return _attempt_response(submission, test, now=now)
        await _finalize_submission(
            submission,
            test,
            db,
            auto_submitted=True,
            finalized_at=now,
        )

    return _attempt_response(submission, test, now=now)


@router.post("/tests/{test_id}/forfeit", response_model=TestAttemptResponse)
async def forfeit_test_attempt(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """
    Auto-submit an in-progress attempt — the saved answers are graded and the
    row is finalized. (Kept under the /forfeit path for client compatibility.)

    Called by the client when the student presses Back, backgrounds the app,
    or otherwise leaves the test mid-attempt. Per the single-attempt policy the
    attempt ends here, but the student keeps credit for whatever they answered.
    Idempotent: if the attempt is already finalized, returns it unchanged.
    """
    test_result = await db.execute(select(Test).where(Test.id == test_id))
    test = test_result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found.")
    await _ensure_test_in_student_grade(test, current_student.id, db)

    now = datetime.now(timezone.utc)
    sub_result = await db.execute(
        select(TestSubmission).where(
            TestSubmission.test_id == test_id,
            TestSubmission.student_id == current_student.id,
        )
    )
    submission = sub_result.scalar_one_or_none()
    if submission is None:
        raise HTTPException(status_code=404, detail="No attempt to submit.")

    if not submission.is_finalized:
        await _finalize_submission(
            submission,
            test,
            db,
            auto_submitted=True,
            finalized_at=now,
        )
    return _attempt_response(submission, test, now=now)


@router.post("/tests/{test_id}/save", status_code=status.HTTP_200_OK)
async def save_test_answers(
    test_id: int,
    payload: TestAnswersSave,
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """
    Autosave answers for an in-progress attempt.

    Treated as a checkpoint — the latest call replaces the saved answer map.
    If the attempt's deadline has passed this finalizes the submission and
    returns 410 so the client can show the result dialog.
    """
    test_result = await db.execute(select(Test).where(Test.id == test_id))
    test = test_result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found.")
    await _ensure_test_in_student_grade(test, current_student.id, db)

    sub_result = await db.execute(
        select(TestSubmission).where(
            TestSubmission.test_id == test_id,
            TestSubmission.student_id == current_student.id,
        )
    )
    submission = sub_result.scalar_one_or_none()
    if submission is None:
        raise HTTPException(status_code=404, detail="No in-progress attempt found.")
    if submission.is_finalized:
        raise HTTPException(status_code=409, detail="Test already submitted.")

    now = datetime.now(timezone.utc)
    if submission.attempt_expires_at and submission.attempt_expires_at <= now:
        await _finalize_submission(
            submission,
            test,
            db,
            auto_submitted=True,
            finalized_at=submission.attempt_expires_at,
        )
        raise HTTPException(status_code=410, detail="Time is up — attempt finalized.")

    submission.answers = payload.answers
    await db.commit()
    return {"saved": True, "remaining_seconds": max(
        0,
        int((submission.attempt_expires_at - now).total_seconds())
        if submission.attempt_expires_at else 0,
    )}


@router.post("/tests/{test_id}/submit", response_model=TestSubmissionResponse, status_code=status.HTTP_201_CREATED)
async def submit_test(
    test_id: int,
    payload: TestSubmissionCreate,
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """
    Finalize the student's attempt at an online test.

    Auto-grades against the question key. If a /start row already exists for
    this student it is finalized in place; otherwise (legacy clients that
    skipped /start) a new finalized submission is created. Submitting after
    the attempt's deadline is treated as auto-submitted.
    """
    # FOR SHARE: holds off a question edit (FOR UPDATE, teacher.py) until
    # this attempt is saved, so the edit then sees it and refuses.
    test_result = await db.execute(
        select(Test).where(Test.id == test_id).with_for_update(read=True))
    test = test_result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found.")
    await _ensure_test_in_student_grade(test, current_student.id, db)
    # /start refuses these; /submit didn't, so a direct submit filed a score
    # for an offline (written) test — shown in marks reports as if the teacher
    # had entered it — or for an unpublished draft, which then locked the
    # student out ("already submitted") once the teacher published it.
    if test.test_type != TestType.online:
        raise HTTPException(status_code=400, detail="Only online tests can be submitted here.")

    now = datetime.now(timezone.utc)
    window_expired = bool(test.expires_at and test.expires_at < now)

    sub_result = await db.execute(
        select(TestSubmission).where(
            TestSubmission.test_id == test_id,
            TestSubmission.student_id == current_student.id,
        )
    )
    submission = sub_result.scalar_one_or_none()

    # An in-progress attempt is graded even if the window just closed (so the
    # student doesn't lose answers they entered before the close); only a
    # student who never started is blocked by the window. See attempt_policy.
    action = resolve_attempt_action(
        has_submission=submission is not None,
        is_finalized=bool(submission and submission.is_finalized),
        window_expired=window_expired,
    )
    if action == "result":
        raise HTTPException(status_code=409, detail="You have already submitted this test.")
    if action == "expired":
        raise HTTPException(status_code=410, detail="Test submission window has expired.")

    if action == "create" and not test.is_published:
        # An attempt already under way may still be finished if the teacher
        # unpublishes mid-test; a new one can't start on a draft.
        raise HTTPException(status_code=400, detail="Test is not published.")
    if action == "create":
        # Legacy / no-start path: create a one-shot finalized row.
        submission = TestSubmission(
            test_id=test_id,
            student_id=current_student.id,
            answers=payload.answers,
            score=None,
            started_at=now,
            attempt_expires_at=now,
            is_finalized=False,
            auto_submitted=payload.auto_submitted,
            school_id=test.school_id,
        )
        db.add(submission)
        try:
            await db.commit()
        except IntegrityError:
            # Another submit created the row first (uidx_submission_test_student).
            await db.rollback()
            raise HTTPException(status_code=409, detail="You have already submitted this test.")
        await db.refresh(submission)

    deadline_passed = window_expired or bool(
        submission.attempt_expires_at and submission.attempt_expires_at <= now
    )
    auto_submitted = payload.auto_submitted or deadline_passed

    finalized_at = (
        submission.attempt_expires_at
        if deadline_passed and submission.attempt_expires_at
        else now
    )
    # Answers sent after the deadline don't count: a client that ignored its
    # timer could answer for as long as it liked and still be scored (40 s
    # past a 1-minute limit scored 10/10). Past the grace window — which
    # covers the app's own auto-submit arriving a little late — score what
    # was saved in time instead.
    late = bool(
        deadline_passed and submission.attempt_expires_at
        and now > submission.attempt_expires_at + timedelta(seconds=SUBMIT_GRACE_SECONDS)
    )
    if not await _finalize_submission(
        submission,
        test,
        db,
        auto_submitted=auto_submitted,
        finalized_at=finalized_at,
        answers=None if late else payload.answers,
    ):
        raise HTTPException(status_code=409, detail="You have already submitted this test.")

    return submission


@router.get("/tests/{test_id}/review")
async def get_test_review(
    test_id: int,
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """
    Return all questions (with correct answers) and the student's submitted
    answers for a completed online test — for read-only review.
    """
    test_result = await db.execute(select(Test).where(Test.id == test_id))
    test = test_result.scalar_one_or_none()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found.")
    # Ownership is the student's own submission (checked below), not their
    # current grade: after an admin moved a student up a grade, their past
    # tests were still listed as completed but opened as "Test not found".
    if test.school_id != current_student.school_id:
        raise HTTPException(status_code=404, detail="Test not found.")

    sub_result = await db.execute(
        select(TestSubmission).where(
            TestSubmission.test_id == test_id,
            TestSubmission.student_id == current_student.id,
        )
    )
    submission = sub_result.scalar_one_or_none()
    if not submission:
        raise HTTPException(status_code=404, detail="No submission found for this test.")
    # Don't leak the answer key while the attempt is still in progress.
    if not submission.is_finalized:
        raise HTTPException(status_code=409, detail="Attempt is still in progress.")

    questions = _personalize_questions_for_review(
        test.questions or [],
        student_id=current_student.id,
        test_id=test.id,
    )
    # Nor while the test is open for anyone else: a student who finished early
    # could read every correct answer and pass them on. Until it closes, the
    # review is the score and their own answers, and says when the key appears.
    still_open = test.expires_at is not None and test.expires_at > datetime.now(timezone.utc)
    if still_open:
        questions = _strip_answer_key(questions)
    # The server's own verdict per question, once the key is shown: the app
    # worked ticks out itself and could disagree with the mark.
    correct = None if still_open else _question_results(
        test, submission.answers or {},
        student_id=current_student.id, test_id=test.id,
    )

    return {
        "test_id": test.id,
        "title": test.title,
        "subject": test.subject,
        "total_marks": test.total_marks,
        "score": submission.score,
        # The app's result dialog after a 409 (a submit whose reply was lost)
        # reads this, so a student who submitted isn't told "Time Up!".
        "auto_submitted": bool(submission.auto_submitted),
        "questions": questions,
        "student_answers": submission.answers or {},
        "correct": correct,
        "answers_available_at": test.expires_at.isoformat() if still_open else None,
        # Zeroed by the expiry sweep without ever opening it — the review says
        # so instead of "Keep practising!" on a test they never saw.
        "missed": is_missed(
            auto_submitted=submission.auto_submitted,
            started_at=submission.started_at,
            attempt_expires_at=submission.attempt_expires_at,
        ),
    }


@router.post("/profile/picture", status_code=status.HTTP_200_OK)
async def upload_profile_picture(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Upload or replace the student's profile picture."""
    reject_if_oversize(file)
    raw = await file.read()
    file_bytes, ext = await run_cpu(validate_and_strip_exif, raw, file.filename or "upload")
    bucket = "mindforge-profiles"
    key = storage_service.profile_object_key(f"profiles/{current_student.id}", ext)
    await storage_service.upload_file(bucket, key, file_bytes)
    public_url = storage_service.get_public_url(bucket, key)

    # The row itself, not get_student_profile_cached: that returns a snapshot
    # with no picture field, and nothing written to it would be saved.
    profile_result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_student.id)
    )
    profile = profile_result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    user_result = await db.execute(select(User).where(User.id == current_student.id))
    student_user = user_result.scalar_one()
    old_url = student_user.profile_pic_url or profile.profile_pic_url
    profile.profile_pic_url = public_url
    student_user.profile_pic_url = public_url

    await db.commit()
    # Drop the previous object so replaced (and legacy predictable-key) photos
    # don't linger in the bucket where they'd stay harvestable.
    await storage_service.delete_by_media_url(old_url)
    return {"profile_pic_url": public_url}


@router.put("/profile/mpin", status_code=status.HTTP_200_OK)
async def change_student_mpin(
    payload: AdminMpinUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Change the student's MPIN after verifying the current one.

    ``AdminMpinUpdate`` validates the shape of ``current_mpin`` and enforces the
    weak-MPIN blocklist on ``new_mpin`` (422 on a predictable PIN) — the same
    strength gate registration and admin resets use."""
    from app.core.security import (
        hash_mpin_async, issue_session, revoke_all_sessions,
    )

    # current_mpin is already shape-validated (6 digits) by the schema, so the
    # bcrypt call can't overflow.
    if not await mpin_matches(current_student, payload.current_mpin, request):
        raise HTTPException(status_code=400, detail="Current MPIN is incorrect.")

    result = await db.execute(select(User).where(User.id == current_student.id))
    student_user = result.scalar_one()
    student_user.mpin_hash = await hash_mpin_async(payload.new_mpin)
    # End every session, including this one, then hand the caller a new pair —
    # changing a suspected-leaked MPIN has to kick whoever else holds a token.
    revoke_all_sessions(student_user)
    await db.commit()
    return {"message": "MPIN updated successfully.", **issue_session(student_user)}


# ─── Homework ──────────────────────────────────────────────────────────────────

@router.get("/homework", response_model=List[HomeworkResponse])
async def get_student_homework(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """List all homework assigned to the student's grade."""
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_student.id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found")

    hw_result = await db.execute(hide_untaken(
        select(Homework)
        .where(
            Homework.grade == profile.grade,
            Homework.school_id == current_student.school_id,
            since(Homework.created_at, await year_started_at(db, current_student.school_id)),
            # Only homework set after the student joined: the teacher's
            # review roster leaves later joiners out of older homework, so
            # it could never be marked and stayed "Pending" for good.
            Homework.created_at >= current_student.created_at,
            Homework.is_no_homework == False,  # noqa: E712
        ),
        Homework.subject, profile.additional_subjects,
    ).order_by(Homework.created_at.desc()))
    return hw_result.scalars().all()


@router.get(
    "/homework/completions",
    response_model=List[StudentHomeworkCompletion],
)
async def get_student_homework_completions(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Return only this student's own completion rows. Homework without a
    row is treated as 'pending' on the client (no entry returned).
    """
    rows = (await db.execute(
        select(HomeworkCompletion).where(
            HomeworkCompletion.student_id == current_student.id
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
async def get_student_broadcasts(
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """List broadcast messages visible to this student (all + grade-specific)."""
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_student.id)
    )
    profile = result.scalar_one_or_none()
    grade = profile.grade if profile else None

    from sqlalchemy import or_
    q = (
        select(Broadcast, User)
        .join(User, Broadcast.sender_id == User.id)
        .where(Broadcast.school_id == current_student.school_id, since(Broadcast.created_at, await year_started_at(db, current_student.school_id)))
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


# ─── Fees ──────────────────────────────────────────────────────────────────────

@router.get("/fees", response_model=StudentFeeSummary)
async def get_my_fees(
    academic_year: Optional[str] = Query(None, max_length=20, description="e.g. '2024-25'"),
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """Get the current student's own fee summary."""

    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    if not academic_year:
        academic_year = await get_current_academic_year_cached(db, current_student.school_id)

    structure_result = await db.execute(
        select(FeeStructure).where(
            FeeStructure.grade == profile.grade,
            FeeStructure.school_id == current_student.school_id,
            FeeStructure.academic_year == academic_year,
        )
    )
    structure = structure_result.scalar_one_or_none()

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

    payments_result = await db.execute(
        select(FeePayment)
        .where(FeePayment.student_id == current_student.id)
        .order_by(FeePayment.paid_at.desc())
    )
    payments = payments_result.scalars().all()
    total_paid = round(sum(p.amount for p in payments), 2)

    pi_result = await db.execute(
        select(PaymentInfo)
        .where(PaymentInfo.school_id == current_student.school_id)
        .order_by(PaymentInfo.slot)
    )
    payment_options_raw = pi_result.scalars().all()

    # The schema gives qr_code_url as a media-proxy URL.
    # An option with no account, UPI ID or QR has nothing to pay to.
    payment_options = [o for o in (PaymentInfoResponse.model_validate(pi)
                                   for pi in payment_options_raw) if payable(o)]

    return StudentFeeSummary(
        student_id=current_student.id,
        student_name=current_student.username,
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


# ─── Dashboard Summary ─────────────────────────────────────────────────────────

@router.get("/dashboard-summary")
async def get_student_dashboard_summary(
    date: Optional[str] = Query(None, description="YYYY-MM-DD, defaults to today"),
    db: AsyncSession = Depends(get_db),
    current_student: User = Depends(get_current_student),
):
    """
    Single aggregated endpoint for the student dashboard.
    Returns timetable, broadcasts, homework, attendance summary,
    pending tests, offline tests, grades, and fees — in one round trip.
    """
    from datetime import datetime, timezone
    from sqlalchemy import or_
    from app.models.attendance import AttendanceStatus

    profile = await get_student_profile_cached(current_student.id, db)
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    today = parse_iso_date(date) if date else school_today()

    # Timetable for today
    config = await get_timetable_config_cached(db, current_student.school_id)
    period_time_map: dict[int, tuple[str, str]] = {}
    if config and config.period_times:
        for pt in config.period_times:
            period_time_map[pt["period"]] = (pt["start"], pt["end"])

    TeacherAlias = aliased(User, name="teacher_alias")
    timetable_rows = (await db.execute(
        select(TimetableSlot, TeacherAlias.username)
        .outerjoin(TeacherAlias, slot_teacher_join(TimetableSlot, TeacherAlias, school_today()))
        .where(TimetableSlot.grade == profile.grade,
               TimetableSlot.school_id == current_student.school_id,
               TimetableSlot.slot_date == today)
        .order_by(TimetableSlot.period_number)
    )).all()
    timetable = [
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

    # Broadcasts
    bc_rows = (await db.execute(
        select(Broadcast, User)
        .join(User, Broadcast.sender_id == User.id)
        .where(Broadcast.school_id == current_student.school_id, since(Broadcast.created_at, await year_started_at(db, current_student.school_id)))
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

    # Homework ("no homework" markers are workflow-only)
    homework = (await db.execute(hide_untaken(
        select(Homework).where(
            Homework.grade == profile.grade,
            Homework.school_id == current_student.school_id,
            since(Homework.created_at, await year_started_at(db, current_student.school_id)),
            # Only homework set after the student joined: the teacher's
            # review roster leaves later joiners out of older homework, so
            # it could never be marked and stayed "Pending" for good.
            Homework.created_at >= current_student.created_at,
            Homework.is_no_homework == False,  # noqa: E712
        ),
        Homework.subject, profile.additional_subjects,
    ).order_by(Homework.created_at.desc()))).scalars().all()

    # Attendance summary
    att_row = (await db.execute(
        select(
            func.count(Attendance.id).label("total"),
            func.sum(
                func.cast(Attendance.status == AttendanceStatus.present,
                          type_=func.count(Attendance.id).type)
            ).label("present"),
        ).where(
            Attendance.student_id == current_student.id,
            # The same cut-offs as /attendance/summary.
            since(Attendance.created_at, await year_started_at(db, current_student.school_id)),
            not_on_holiday(current_student.school_id),
        )
    )).one()
    att_total = att_row.total or 0
    att_present = att_row.present or 0
    attendance = AttendanceSummary(
        student_id=current_student.id,
        total_classes=att_total,
        present_count=att_present,
        absent_count=att_total - att_present,
        attendance_percentage=round((att_present / att_total * 100) if att_total > 0 else 0.0, 2),
    )

    # Tests
    await _sweep_expired_attempts_for_student(current_student.id, db)
    now = datetime.now(timezone.utc)
    submitted_ids = {
        row[0] for row in (await db.execute(
            select(TestSubmission.test_id).where(
                TestSubmission.student_id == current_student.id,
                TestSubmission.is_finalized == True,  # noqa: E712
            )
        )).all()
    }
    pending_q = select(Test).where(
        Test.grade == profile.grade, Test.school_id == current_student.school_id,
        since(Test.created_at, await year_started_at(db, current_student.school_id)),
        Test.is_published == True,
        Test.test_type == "online", Test.expires_at > now,
    )
    if submitted_ids:
        pending_q = pending_q.where(Test.id.notin_(submitted_ids))
    pending_q = _apply_subject_filter(pending_q, profile)
    pending_tests = (await db.execute(pending_q.order_by(Test.created_at.desc()))).scalars().all()
    offline_q = select(Test).where(
        Test.grade == profile.grade, Test.school_id == current_student.school_id,
        since(Test.created_at, await year_started_at(db, current_student.school_id)),
        Test.test_type == TestType.offline, Test.is_published == True
    )
    offline_q = _apply_subject_filter(offline_q, profile)
    offline_tests = (await db.execute(offline_q.order_by(Test.created_at.desc()))).scalars().all()

    # Grades
    grades = (await db.execute(
        select(Grade).where(Grade.student_id == current_student.id).order_by(Grade.created_at.desc())
    )).scalars().all()

    # Fees (skip presigned QR URL resolution — dashboard only needs amounts)
    academic_year = await get_current_academic_year_cached(db, current_student.school_id)
    structure = (await db.execute(
        select(FeeStructure).where(
            FeeStructure.grade == profile.grade,
            FeeStructure.school_id == current_student.school_id,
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
        select(FeePayment).where(FeePayment.student_id == current_student.id).order_by(FeePayment.paid_at.desc())
    )).scalars().all()
    total_paid = round(sum(p.amount for p in payments), 2)
    fees = StudentFeeSummary(
        student_id=current_student.id, academic_year=academic_year, grade=profile.grade,
        total_fee=total_fee, total_paid=total_paid, balance_due=balance_due(total_fee, total_paid),
        fee_set=structure is not None,
        base_amount=base_amount, economics_fee=economics_fee,
        computer_fee=computer_fee, ai_fee=ai_fee,
        payments=[FeePaymentResponse.model_validate(p) for p in payments],
        payment_options=[],  # Not needed on dashboard; use /fees for full detail
    )

    return {
        "timetable": timetable,
        "broadcasts": broadcasts,
        "homework": [HomeworkResponse.model_validate(h) for h in homework],
        "attendance": attendance,
        # Without the key: these are tests the student has not taken yet.
        "pending_tests": _tests_without_answers(pending_tests),
        "offline_tests": _tests_without_answers(offline_tests),
        # Class high/low and the missed flag, as on /grades: without it the
        # home chart drew a test the student never took as a 0% mark.
        "grades": await _attach_class_stats(db, grades, current_student.school_id),
        "fees": fees,
    }
