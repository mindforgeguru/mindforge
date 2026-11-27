"""
Optional subjects: a student sees, is told about, and is graded on a test in
an optional subject only if they chose that subject.

The pending/offline lists already hid such tests from everyone else, but the
missed-test sweep, the "New quiz available" push and /start went by grade
alone. When an Economics quiz closed, every student in the grade who doesn't
take Economics got a 0 for it.
"""

from typing import Any, Iterable, Optional

from sqlalchemy import cast
from sqlalchemy.dialects.postgresql import JSONB

OPTIONAL_SUBJECTS = {
    "ai": "Artificial Intelligence",
    "economics": "Economics",
    "computer": "Computer Applications",
}


def optional_code_for(subject: Optional[str]) -> Optional[str]:
    """The opt-in code when `subject` is optional, else None."""
    for code, name in OPTIONAL_SUBJECTS.items():
        if subject == name:
            return code
    return None


def takes_subject(additional_subjects: Optional[Iterable[Any]], subject: Optional[str]) -> bool:
    """Whether a student with these opt-ins takes `subject`."""
    code = optional_code_for(subject)
    return code is None or code in set(additional_subjects or [])


def takes_subject_clause(profile_column, subject: Optional[str]):
    """SQL filter for `takes_subject`, or None when every student takes it."""
    code = optional_code_for(subject)
    if code is None:
        return None
    return cast(profile_column, JSONB).contains([code])


def untaken_optional_names(additional_subjects: Optional[Iterable[Any]]) -> set:
    """Optional subjects this student did not choose (full names)."""
    chosen = set(additional_subjects or [])
    return {name for code, name in OPTIONAL_SUBJECTS.items() if code not in chosen}


def hide_untaken(query, subject_column, additional_subjects: Optional[Iterable[Any]]):
    """Drop rows in optional subjects the student didn't choose."""
    names = untaken_optional_names(additional_subjects)
    return query.where(subject_column.notin_(names)) if names else query
