"""Attendance on a day that is (or later becomes) a declared holiday.

The marks stay in the database, so lifting the holiday brings them back, but
while the day is a holiday they count toward no percentage, rank, report or XP.
"""
from datetime import date
from typing import Iterable, Tuple

from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.attendance_window import is_declared_holiday
from app.models.attendance import Attendance, AttendanceStatus
from app.models.timetable import TimetableSlot
from app.models.xp import XPReason


def not_on_holiday(school_id: int):
    """`Attendance` rows of days that aren't declared holidays: days with
    timetable slots, every one of them a holiday."""
    holidays = (
        select(TimetableSlot.grade, TimetableSlot.slot_date)
        .where(TimetableSlot.school_id == school_id)
        .group_by(TimetableSlot.grade, TimetableSlot.slot_date)
        .having(func.bool_and(TimetableSlot.is_holiday))
    )
    return tuple_(Attendance.grade, Attendance.date).not_in(holidays)


async def is_holiday(db: AsyncSession, school_id: int, grade: int, day: date) -> bool:
    return is_declared_holiday((await db.execute(
        select(TimetableSlot.is_holiday).where(
            TimetableSlot.school_id == school_id,
            TimetableSlot.grade == grade,
            TimetableSlot.slot_date == day,
        )
    )).scalars().all())


async def holidays_among(db: AsyncSession, school_id: int, *conditions) -> set[Tuple[int, date]]:
    """(grade, day) pairs that are declared holidays now."""
    return {tuple(r) for r in (await db.execute(
        select(TimetableSlot.grade, TimetableSlot.slot_date)
        .where(TimetableSlot.school_id == school_id, *conditions)
        .group_by(TimetableSlot.grade, TimetableSlot.slot_date)
        .having(func.bool_and(TimetableSlot.is_holiday))
    )).all()}


async def sync_attendance_xp(db: AsyncSession, school_id: int, grade: int, day: date,
                             *, was: bool) -> None:
    """After a timetable change: take attendance XP back when the day has just
    become a holiday, return it when a holiday has just been lifted."""
    now = await is_holiday(db, school_id, grade, day)
    if now == was:
        return
    from app.services import xp_service  # heavy; and avoids an import cycle
    marks = (await db.execute(
        select(Attendance.student_id, Attendance.period).where(
            Attendance.school_id == school_id,
            Attendance.grade == grade,
            Attendance.date == day,
            Attendance.status == AttendanceStatus.present,
        )
    )).all()
    for student_id, period in marks:
        ref = f"{day.isoformat()}:{period}"
        if now:
            await xp_service.revoke_xp(
                db, student_id=student_id, reasons=[XPReason.ATTENDANCE], reference_id=ref)
        else:
            await xp_service.award_xp(
                db, student_id=student_id, reason=XPReason.ATTENDANCE,
                amount=xp_service.ATTENDANCE_XP, reference_id=ref,
                description=f"Present on {day.isoformat()} (Period {period})")
    if marks:
        # Open attendance screens show figures that have just changed.
        from app.services.realtime_service import publish_to_grade
        await publish_to_grade(
            db, school_id=school_id, grade=grade, include_staff=True,
            payload={"event": "attendance_updated", "date": day.isoformat(), "grade": grade})


async def sync_lifted(db: AsyncSession, school_id: int,
                      before: Iterable[Tuple[int, date]]) -> None:
    for grade, day in before:
        await sync_attendance_xp(db, school_id, grade, day, was=True)
