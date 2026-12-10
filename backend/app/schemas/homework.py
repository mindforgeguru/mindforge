"""
Pydantic schemas for Homework and Broadcast.
"""

from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, model_validator

from app.models.homework import HomeworkType
from app.schemas.bounds import Required, Subject, SchoolGrade, Text


class HomeworkCreate(BaseModel):
    grade: SchoolGrade
    subject: Subject(100)
    title: Required(300)
    description: Optional[Text(2000)] = None
    homework_type: HomeworkType = HomeworkType.written
    test_id: Optional[int] = None
    due_date: Optional[date] = None


class NoHomeworkCreate(BaseModel):
    """Record a grade-wide 'no homework today' marker."""
    grade: SchoolGrade


class HomeworkResponse(BaseModel):
    id: int
    teacher_id: int
    grade: int
    subject: str
    title: str
    description: Optional[str] = None
    homework_type: HomeworkType
    test_id: Optional[int] = None
    due_date: Optional[date] = None
    created_at: datetime
    # True once every current roster student for the grade has a recorded
    # completion status — i.e. the teacher review is finished. False means the
    # assignment still needs reviewing. Only computed by the teacher list
    # endpoint; defaults False elsewhere.
    review_complete: bool = False

    model_config = {"from_attributes": True}


class HomeworkCompletionRecord(BaseModel):
    """One student's completion status, used in bulk upsert payload."""
    student_id: int
    completed: bool


class HomeworkCompletionBulkUpdate(BaseModel):
    records: List[HomeworkCompletionRecord]


class HomeworkCompletionDetail(BaseModel):
    """Teacher-facing row: the student's identity plus their status.

    `was_absent` is True if the student has any absent attendance row on
    the homework's date. The teacher screen renders these rows as locked
    (incomplete, no toggle) — a student who didn't attend cannot have
    completed that day's homework.
    """
    student_id: int
    username: str
    completed: bool
    marked_at: Optional[datetime] = None
    was_absent: bool = False


class HomeworkCompletionsResponse(BaseModel):
    """Wraps the per-student rows with metadata the teacher screen needs:
    which date attendance was checked against, and whether attendance has
    been recorded at all (to gate the Submit button).

    `attendance_required` is False on a holiday or a day the grade has no
    lessons: there is no attendance to take, so Submit must not wait for it.
    """
    attendance_date: str  # YYYY-MM-DD
    attendance_recorded: bool
    attendance_required: bool = True
    students: List[HomeworkCompletionDetail]
    # Which homework this is. The screen had only an id, so with two
    # assignments for one grade the teacher couldn't tell which they were
    # marking (2026-12-10).
    subject: Optional[str] = None
    title: Optional[str] = None


class StudentHomeworkCompletion(BaseModel):
    """Student/parent-facing: which homework was completed.

    Absence of an entry means the teacher hasn't recorded a status yet —
    treat as 'pending' on the client.
    """
    homework_id: int
    completed: bool
    marked_at: Optional[datetime] = None


class BroadcastCreate(BaseModel):
    title: Required(200)
    message: Required(2000)
    target_type: Literal["all", "grade"] = "all"
    target_grade: Optional[SchoolGrade] = None

    @model_validator(mode="after")
    def _grade_needs_a_grade(self):
        # Stored without one, a grade broadcast reached nobody.
        if self.target_type == "grade" and self.target_grade is None:
            raise ValueError("Choose the grade to send this to.")
        if self.target_type == "all":
            self.target_grade = None
        return self


class BroadcastResponse(BaseModel):
    id: int
    sender_id: int
    sender_username: str
    title: str
    message: str
    target_type: str
    target_grade: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}
