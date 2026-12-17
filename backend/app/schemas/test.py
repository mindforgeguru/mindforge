"""
Pydantic schemas for Test and TestSubmission.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import model_validator, BaseModel, Field, field_validator

from app.models.test import TestType
from app.schemas.bounds import Answers, Marks


class TestGenerationParams(BaseModel):
    """Parameters for AI test generation."""
    title: str
    grade: int
    subject: str
    chapter: str
    test_type: TestType = TestType.online
    # Question type counts
    mcq_count: int = 5
    fill_blank_count: int = 3
    true_false_count: int = 2
    match_following_count: int = 0  # pairs, 1 mark each
    vsa_count: int = 2              # Very Short Answer / One-Word (1 mark)
    # Offline-only question types
    # Counts the student ATTEMPTS; the paper offers spares (core/paper_choices).
    short_answer_count: int = 0     # 3 marks each, attempt any n of n+1
    long_answer_count: int = 0      # 5 marks each, attempt any n of n+2
    diagram_count: int = 0          # 5 marks each
    include_numericals: bool = False
    time_limit_minutes: Optional[int] = None
    has_database_context: bool = False  # True when DB docs were included
    # Source distribution percentages (must sum to 100)
    src_pct_p: int = 20    # [P]  exact from past test paper
    src_pct_e: int = 20    # [E]  exact from back exercise
    src_pct_np: int = 20   # [~P] AI-like past paper
    src_pct_ne: int = 20   # [~E] AI-like exercise
    src_pct_ai: int = 20   # [AI] fully AI-generated
    # The school's exam board (ICSE / CBSE / typed), set by the server.
    board: str = "ICSE"
    # Offline only: the teacher's own instructions for the paper (kinds of
    # questions, marks, topics...). They win over the counts above where they
    # differ; the question-paper skill's rules still apply.
    instructions: str = ""


class TestCreate(BaseModel):
    title: str
    grade: int
    subject: str
    source_file_url: Optional[str] = None
    test_type: TestType = TestType.online
    questions: Optional[List[Dict[str, Any]]] = None
    total_marks: float = 0.0
    time_limit_minutes: Optional[int] = None
    is_published: bool = False


class TestUpdate(BaseModel):
    is_published: Optional[bool] = None
    title: Optional[str] = None


class TestResponse(BaseModel):
    id: int
    title: str
    teacher_id: int
    grade: int
    subject: str
    source_file_url: Optional[str] = None
    answer_key_url: Optional[str] = None
    test_type: TestType
    questions: Optional[List[Dict[str, Any]]] = None
    total_marks: float
    time_limit_minutes: Optional[int] = None
    is_published: bool
    is_graded: bool = False
    # Auto-quiz progress: 'ready' (normal/manual + finished auto-quiz),
    # 'generating' (auto-quiz placeholder, being built), or 'failed'.
    auto_generated: bool = False
    generation_status: str = "ready"
    generation_error: Optional[str] = None
    created_at: datetime
    expires_at: Optional[datetime] = None
    published_at: Optional[datetime] = None
    # Whether the requesting teacher may edit/delete/publish this test (#40).
    # Only the school-wide /tests listing computes it; responses about a test
    # the teacher just created or changed are always theirs, hence the default.
    can_manage: bool = True
    # True once a student has started (online) or a mark is saved (offline):
    # the questions can't change, so the editor shows them read-only instead
    # of refusing only at Save, after the edits were made.
    questions_locked: bool = False

    model_config = {"from_attributes": True}


class OfflineGradeEntry(BaseModel):
    student_id: int
    # Bounded and finite: a bare float let NaN reach the database (a generic
    # "out of range" 422) instead of a readable refusal.
    marks_obtained: Marks


class OfflineGradesBulk(BaseModel):
    grades: List[OfflineGradeEntry]
    # Students whose earlier mark the teacher cleared. A blank field used to be
    # skipped, so a mark entered for the wrong (or an absent) student could not
    # be taken back, while the sheet still said "Grades saved successfully!".
    cleared: List[int] = []

    @model_validator(mode="after")
    def _cleared_not_also_marked(self):
        if set(self.cleared) & {g.student_id for g in self.grades}:
            raise ValueError("A student can't be both marked and cleared.")
        return self

    @field_validator("grades")
    @classmethod
    def _each_student_once(cls, grades: List[OfflineGradeEntry]):
        # Listing a student twice saved two marks for one test, both counted
        # in averages. Ask for one mark per student instead of guessing.
        seen = set()
        for g in grades:
            if g.student_id in seen:
                raise ValueError("A student is listed twice. Enter one mark per student.")
            seen.add(g.student_id)
        return grades


class TestSubmissionCreate(BaseModel):
    """Sent by student when submitting their answers."""
    answers: Answers  # {question_id: answer_given}
    auto_submitted: bool = False


class TestAnswersSave(BaseModel):
    """Autosave during an in-progress attempt."""
    answers: Answers


class TestSubmissionResponse(BaseModel):
    id: int
    test_id: int
    student_id: int
    answers: Optional[Dict[str, Any]] = None
    score: Optional[float] = None
    submitted_at: datetime
    auto_submitted: bool

    model_config = {"from_attributes": True}


class TestAttemptResponse(BaseModel):
    """Returned by /tests/{id}/start. Drives the in-progress attempt UI."""
    submission_id: int
    test_id: int
    title: str
    subject: str
    total_marks: float
    time_limit_minutes: Optional[int] = None
    questions: List[Dict[str, Any]]
    saved_answers: Dict[str, Any]
    started_at: datetime
    attempt_expires_at: datetime
    remaining_seconds: int
    is_finalized: bool
    score: Optional[float] = None
    auto_submitted: bool


class TestQuestionsUpdate(BaseModel):
    """The teacher's question editor. Each question is the free-form dict the
    generator produces, but it must be an object with numeric marks — the
    untyped body let a malformed one through to a 500."""
    questions: List[Dict[str, Any]] = Field(max_length=200)

    @field_validator("questions")
    @classmethod
    def _numeric_marks(cls, v: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        for q in v:
            marks = q.get("marks", 1)
            if isinstance(marks, bool) or not isinstance(marks, (int, float)) or not 0 < marks <= 100:
                raise ValueError("Each question's marks must be a number from 1 to 100.")
        return v
