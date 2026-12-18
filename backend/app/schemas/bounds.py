"""
Bounded field types shared by the request schemas.

Each limit mirrors a database constraint — a VARCHAR length, a NUMERIC
precision, a CHECK — so out-of-range input is refused as a 422 naming the
field, instead of reaching Postgres and coming back as a 500. Floats refuse
NaN and Infinity, which JSON parsing lets through.
"""

from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints

from app.core.text_clean import clean_if_text, drop_unstorable

GRADES = (8, 9, 10)


def _school_grade(v: int) -> int:
    if v not in GRADES:
        raise ValueError("Grade must be 8, 9, or 10.")
    return v


SchoolGrade = Annotated[int, AfterValidator(_school_grade)]

# A period in the day; the admin's timetable settings allow up to 12.
Period = Annotated[int, Field(ge=1, le=12)]

# NUMERIC(10, 2): below 10^8.
Money = Annotated[float, Field(ge=0, lt=100_000_000, allow_inf_nan=False)]
# At least one paisa: with gt=0, ₹0.001 passed and was stored as ₹0.00.
PositiveMoney = Annotated[float, Field(ge=0.01, lt=100_000_000, allow_inf_nan=False)]

# NUMERIC(6, 2): below 10^4.
Marks = Annotated[float, Field(ge=0, lt=10_000, allow_inf_nan=False)]
PositiveMarks = Annotated[float, Field(gt=0, lt=10_000, allow_inf_nan=False)]


def Text(max_length: int):
    """Free text up to `max_length`, may be empty. Invisible and
    direction-control characters are dropped first (`clean_text`)."""
    return Annotated[str, StringConstraints(max_length=max_length),
                     BeforeValidator(clean_if_text)]


def Required(max_length: int):
    """Text that must say something: cleaned (`clean_text`), trimmed, then
    1..`max_length`, so a title of only invisible characters is refused."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length),
                     BeforeValidator(clean_if_text)]


# A test attempt's answers: question id -> the student's answer. The app only
# sends text. 200 answers of up to 5,000 characters (a long-answer essay) caps a
# save at about 1 MB; it was unbounded, and the app autosaves every 20 seconds.
# Unstorable characters are dropped, not refused: one pasted NUL or half an
# emoji failed every save and the submit, good answers included (2026-12-18).
Answers = Annotated[
    dict[
        Annotated[str, StringConstraints(max_length=20)],
        Annotated[str, StringConstraints(max_length=5000)],
    ],
    Field(max_length=200),
    BeforeValidator(drop_unstorable),
]


def _canonical_subject(v: str) -> str:
    # Lazy import: app.core.subjects is plain data, but keep bounds import-light.
    from app.core.subjects import normalize_subject
    return normalize_subject(v) or v if v else v


def Subject(max_length: int = 100):
    """A required subject, stored in the app's spelling when it's one of the
    app's subjects ("maths" → "Mathematics", "physics" → "Physics").

    Subjects were free text, so the same subject was stored several ways
    ("maths", "Mathematics"): per-subject filters split, and exact-name rules
    like the optional-subject check (Economics, Computer, AI) missed the
    variants. Anything not on the list (Hindi, "Library") is kept as typed.
    """
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                            max_length=max_length),
                     BeforeValidator(clean_if_text),
                     AfterValidator(_canonical_subject)]


def OptionalSubject(max_length: int = 100):
    """As `Subject`, but may be empty (a timetable slot with no subject)."""
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=max_length),
                     BeforeValidator(clean_if_text),
                     AfterValidator(_canonical_subject)]
