"""Pydantic schemas for the auto-presentation feature."""

from datetime import date, datetime, timedelta
from typing import Annotated, List, Optional

from pydantic import AfterValidator, BaseModel, Field, field_validator

from app.core.school_time import school_today
from app.schemas.bounds import Text


# ── Responses ────────────────────────────────────────────────────────────────


class PresentationSlideOut(BaseModel):
    """A single slide in the deck."""
    id: int
    slide_index: int
    title: str
    body_md: str
    speaker_notes: str
    last_edited_by_username: Optional[str] = None
    last_edited_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PresentationProgressOut(BaseModel):
    """One teacher's pace through a presentation."""
    teacher_id: int
    teacher_username: str
    current_slide_index: int
    periods_used: int
    updated_at: datetime

    model_config = {"from_attributes": True}


class PresentationPeriodLogOut(BaseModel):
    """One period record."""
    id: int
    teacher_id: int
    teacher_username: str
    period_date: date
    period_number: Optional[int] = None
    slides_covered_from: int
    slides_covered_to: int
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PresentationListItem(BaseModel):
    """Row in the school-wide list. One row per (teacher_progress) so the
    same chapter taught by three teachers shows three cards."""
    presentation_id: int
    grade: int
    subject: str
    chapter_name: str
    status: str
    total_slides: int
    recommended_periods: int
    default_slides_per_period: int
    created_by_teacher_id: Optional[int] = None  # maker's account is gone
    created_by_username: str
    created_at: datetime

    # Per-teacher progress fields (for the teacher who owns this card row).
    teacher_id: int
    teacher_username: str
    current_slide_index: int
    periods_used: int

    @property
    def progress_pct(self) -> float:
        if self.total_slides <= 0:
            return 0.0
        return round(100.0 * self.current_slide_index / self.total_slides, 1)


class PresentationDetail(BaseModel):
    """Full presentation: meta + slides + every teacher's progress + logs."""
    id: int
    grade: int
    subject: str
    chapter_name: str
    status: str
    failure_reason: Optional[str] = None
    total_slides: int
    recommended_periods: int
    default_slides_per_period: int
    created_by_teacher_id: Optional[int] = None  # maker's account is gone
    created_by_username: str
    created_at: datetime
    last_edited_by_username: Optional[str] = None
    last_edited_at: Optional[datetime] = None

    slides: List[PresentationSlideOut]
    all_progress: List[PresentationProgressOut]
    period_logs: List[PresentationPeriodLogOut]

    # Convenience fields for the calling teacher. `my_adopted` distinguishes
    # "I've adopted this deck for my class" from "I'm browsing/uploading but
    # haven't added it to my dashboard yet". The progress numbers below are
    # only meaningful when my_adopted is true.
    my_adopted: bool = False
    can_delete: bool = False
    my_current_slide_index: int = 0
    my_periods_used: int = 0
    my_slides_left: int = 0
    my_periods_left: int = 0
    my_slides_per_period_suggested: int = 0


class ExistingPresentation(BaseModel):
    """The deck a chapter already has, for "use it or create a new one"."""
    presentation_id: int
    status: str
    grade: int
    subject: str
    chapter_name: str
    total_slides: int
    created_by_username: str
    created_at: datetime
    # Teachers part-way through it this school year; a new deck restarts them.
    teaching_count: int = 0


class PresentationCreateResponse(BaseModel):
    presentation_id: int
    status: str


# ── Inputs ───────────────────────────────────────────────────────────────────


SLIDE_BODY_MAX = 10_000
SLIDE_NOTES_MAX = 5_000


class PresentationSlidePatch(BaseModel):
    # Invisible characters dropped, as in every typed text (QA 2026-12-18).
    title: Optional[Text(300)] = None
    # Bounded (QA 2026-12-12): a 200,000-character body was accepted and then
    # sent to every teacher opening the deck, and to the AI when quizzing it.
    # Generated slides run to ~850 characters of body and ~300 of notes.
    body_md: Optional[Text(SLIDE_BODY_MAX)] = None
    speaker_notes: Optional[Text(SLIDE_NOTES_MAX)] = None

    @field_validator("title")
    @classmethod
    def trim_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Slide title cannot be empty.")
        return v


def _period_date(v: date) -> date:
    # A phone east of India may already be on the next day, hence the +1.
    today = school_today()
    if v > today + timedelta(days=1):
        raise ValueError("That date is in the future.")
    if v < today - timedelta(days=366):
        raise ValueError("That date is more than a year ago.")
    return v


PeriodDate = Annotated[date, AfterValidator(_period_date)]


class PresentationPeriodLogCreate(BaseModel):
    period_date: PeriodDate
    period_number: Optional[int] = Field(None, ge=1, le=12)
    slides_covered_to: int = Field(..., ge=0)
    # Invisible characters dropped, as in every typed note (QA 2026-12-17).
    notes: Optional[Text(1000)] = None


class PresentationPeriodLogPatch(BaseModel):
    """Edit an existing period log. All fields optional — only the ones sent
    are changed. Editing never schedules an auto-quiz."""
    period_date: Optional[PeriodDate] = None
    period_number: Optional[int] = Field(None, ge=1, le=12)
    slides_covered_to: Optional[int] = Field(None, ge=0)
    # Invisible characters dropped, as in every typed note (QA 2026-12-17).
    notes: Optional[Text(1000)] = None


# ── Pick-from-database flow ──────────────────────────────────────────────────


class AvailableChapter(BaseModel):
    """One chapter of the school's database and the presentation it already
    has. A deck whose chapter PDF isn't in the database is listed too, with no
    chapter_document_id: it can be used, but not made again from here."""
    chapter_document_id: Optional[int] = None
    teacher_id: Optional[int] = None
    teacher_username: Optional[str] = None
    grade: int
    subject: str
    chapter_name: str
    original_filename: Optional[str] = None
    created_at: datetime
    existing_presentation_id: Optional[int] = None
    existing_presentation_status: Optional[str] = None
    existing: Optional[ExistingPresentation] = None


class FromChapterRequest(BaseModel):
    chapter_document_id: int
    # Frontend may want to override the display name (e.g. typo fix) without
    # editing the original chapter doc. NULL → inherit from the chapter doc.
    chapter_name_override: Optional[Text(300)] = None
    # Make a new deck even though the chapter has one; it replaces the old one.
    replace: bool = False


# ── Library (school-wide presentation browser) ───────────────────────────────


class LibraryPresentation(BaseModel):
    """One row in the school-wide presentations library. Distinct from
    PresentationListItem which is keyed per (teacher, presentation) — the
    library shows one row per *presentation* with adopter aggregates."""
    presentation_id: int
    grade: int
    subject: str
    chapter_name: str
    status: str
    total_slides: int
    recommended_periods: int
    default_slides_per_period: int
    created_by_username: str
    created_at: datetime
    adopter_count: int
    completed_count: int  # how many teachers have finished it
    already_adopted_by_me: bool
    # Status of the caller's progress through this deck. mutually exclusive
    # with adopted/not-adopted:
    #   already_adopted_by_me=false → "Adopt for my class" button
    #   already_adopted_by_me=true, my_is_completed=false → "On your dashboard"
    #   already_adopted_by_me=true, my_is_completed=true → "Completed" pill
    my_is_completed: bool = False
    # Most recent updated_at across the completed-progress rows (NULL when
    # the deck has not been completed by any teacher). Used by the library
    # tab to sort the Completed group by date-of-completion desc.
    last_completion_at: Optional[datetime] = None
    # School-wide lifecycle bucket. Mutually exclusive; computed from
    # adopter_count + completed_count + status:
    #   PROCESSING / FAILED status → "PENDING"
    #   READY + no adopters         → "PENDING"
    #   READY + adopters > completed → "ONGOING"
    #   READY + adopters == completed > 0 → "COMPLETED"
    lifecycle_state: str = "PENDING"
    can_delete: bool = False
