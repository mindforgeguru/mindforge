"""
Pydantic schemas for Timetable.
"""

from datetime import date, time, timedelta
from typing import Annotated, Any, Optional

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.core.school_time import school_today
from app.schemas.bounds import OptionalSubject, Period, SchoolGrade, Text


_HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class PeriodTime(BaseModel):
    period: int = Field(ge=1, le=12)
    start: str = Field(pattern=_HHMM)   # "HH:MM"
    end: str = Field(pattern=_HHMM)     # "HH:MM"


class TimetableConfigCreate(BaseModel):
    periods_per_day: int = Field(ge=1, le=12)
    enable_weekends: bool = False
    # Was list[Any]: one malformed entry ("junk", or a period with no "end")
    # was stored as-is, and every student and parent timetable and dashboard in
    # the school then 500'd reading pt["period"] / pt["end"].
    period_times: Optional[list[PeriodTime]] = None

    @model_validator(mode="after")
    def _periods_make_sense(self) -> "TimetableConfigCreate":
        times = self.period_times or []
        seen: set[int] = set()
        for pt in times:
            if pt.period > self.periods_per_day:
                raise ValueError(f"Period {pt.period} is beyond the {self.periods_per_day} periods a day.")
            if pt.period in seen:
                raise ValueError(f"Period {pt.period} is listed twice.")
            seen.add(pt.period)
            if pt.end <= pt.start:
                raise ValueError(f"Period {pt.period}: end time must be after start time.")
        ordered = sorted(times, key=lambda p: p.period)
        for a, b in zip(ordered, ordered[1:]):
            if b.start < a.end:
                raise ValueError(f"Period {b.period} starts before period {a.period} ends.")
        return self


class TimetableConfigResponse(BaseModel):
    id: int
    periods_per_day: int
    enable_weekends: bool
    period_times: Optional[list[Any]] = None
    created_by_admin_id: Optional[int] = None

    model_config = {"from_attributes": True}


class TimetableSlotSnapshot(BaseModel):
    """The slot as the editor last loaded it (J-21 / #39). `exists=False`
    means the period was empty."""
    exists: bool
    subject: Optional[str] = None
    teacher_id: Optional[int] = None
    is_holiday: bool = False
    comment: Optional[str] = None


def _slot_date(v: date) -> date:
    today = school_today()
    if abs(v - today) > timedelta(days=366):
        raise ValueError("Choose a date within a year of today.")
    return v


SlotDate = Annotated[date, AfterValidator(_slot_date)]


def _class_time(v: time) -> time:
    # A number, or "09:00Z", was read as a time with a timezone, which can't be
    # compared with the other one or stored (QA 2026-12-18).
    if v.tzinfo is not None:
        raise ValueError("Enter the time as HH:MM.")
    return v


ClassTime = Annotated[time, AfterValidator(_class_time)]


class TimetableSlotCreate(BaseModel):
    grade: SchoolGrade
    slot_date: SlotDate      # specific calendar date
    period_number: Period
    subject: Optional[OptionalSubject(100)] = None
    teacher_id: Optional[int] = None
    start_time: Optional[ClassTime] = None
    end_time: Optional[ClassTime] = None
    is_holiday: bool = False
    comment: Optional[Text(300)] = None
    # Sent by editors so a save can't silently overwrite someone else's
    # change; omitted by older app versions, which keep last-write-wins.
    expected: Optional[TimetableSlotSnapshot] = None


class TimetablePeriodClear(BaseModel):
    """Take one period off a day, if it's still as the editor loaded it."""
    grade: SchoolGrade
    slot_date: SlotDate
    period_number: Period
    expected: TimetableSlotSnapshot


class TimetableSlotUpdate(BaseModel):
    subject: Optional[OptionalSubject(100)] = None
    teacher_id: Optional[int] = None
    start_time: Optional[ClassTime] = None
    end_time: Optional[ClassTime] = None
    is_holiday: Optional[bool] = None
    comment: Optional[Text(300)] = None


class TimetableSlotResponse(BaseModel):
    id: int
    grade: int
    slot_date: date
    period_number: int
    subject: Optional[str] = None
    teacher_id: Optional[int] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    is_holiday: bool
    comment: Optional[str] = None
    # Who teaches it, for the teacher's Full Timetable (2026-12-10: it had
    # only an id, so every period showed a blank line where the name goes).
    # None when unassigned, or a current/future period whose teacher left.
    teacher_username: Optional[str] = None

    model_config = {"from_attributes": True}


class TimetableSlotWithTeacherResponse(BaseModel):
    """Enriched slot response that includes the teacher's username and period
    times resolved from the admin timetable config."""
    id: int
    grade: int
    slot_date: str           # "YYYY-MM-DD" string
    period_number: int
    subject: Optional[str] = None
    teacher_id: Optional[int] = None
    teacher_username: Optional[str] = None
    start_time: Optional[str] = None   # "HH:MM" string
    end_time: Optional[str] = None
    is_holiday: bool
    comment: Optional[str] = None
