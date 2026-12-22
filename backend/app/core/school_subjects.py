"""The subjects a school teaches, set by its admin (2026-12-22).

One list per school, each subject once, with the grades that study it. Teachers
only pick from it. `schools.subjects` is NULL until the admin changes the list,
which means the app's own subjects for every grade.

Removing a subject hides it from new work only: past homework, tests, marks and
timetables keep its name.
"""

import unicodedata
from typing import Any, Iterable, List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.subjects import GRADES, SUBJECTS, normalize_subject
from app.core.username_identity import has_hidden_characters
from app.models.school import School

MAX_SUBJECTS = 40
MAX_NAME = 60

# Letters (any script, with their marks), digits, spaces and the signs subject
# names use. The names go into AI prompts, so quotes and brackets stay out.
_SIGNS = set(" &-.,'/()+")


class SchoolSubjectsError(ValueError):
    """Why a list can't be saved, in words for the admin."""


def subject_key(name: str) -> str:
    """Two names with the same key are one subject: capitals, spaces, "and"/"&"
    and punctuation don't make a second copy, nor does "Maths" for Mathematics."""
    name = normalize_subject(name) or name
    text = unicodedata.normalize("NFKC", name).casefold().replace("&", " and ")
    words = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split()
    return "".join(words)


def _clean_name(raw: Any) -> str:
    name = " ".join(str(raw or "").replace("\u2019", "'").split())
    name = unicodedata.normalize("NFC", name)
    if not any(unicodedata.category(c)[0] in "LN" for c in name):
        raise SchoolSubjectsError("Enter the subject's name.")
    if len(name) > MAX_NAME:
        raise SchoolSubjectsError(f"Keep the subject's name to {MAX_NAME} characters.")
    if has_hidden_characters(name) or not all(
            c in _SIGNS or unicodedata.category(c)[0] in "LMN" for c in name):
        raise SchoolSubjectsError(
            f"“{name}” has a character that can't be used in a subject's name.")
    # The app's own spelling, so optional subjects and old records still match.
    return normalize_subject(name) or name[0].upper() + name[1:]


def default_subjects() -> List[dict]:
    return [{"name": s, "grades": list(GRADES)} for s in SUBJECTS]


def school_subjects(stored: Optional[list]) -> List[dict]:
    """The school's list, or the app's subjects while the admin hasn't set one."""
    return stored if stored else default_subjects()


def checked_school_subjects(items: Iterable[dict], offered: Iterable[int]) -> List[dict]:
    """The list as it will be stored; raises SchoolSubjectsError with a reason."""
    out: List[dict] = []
    seen: dict[str, str] = {}
    for item in items:
        name = _clean_name(item.get("name"))
        key = subject_key(name)
        if key in seen:
            raise SchoolSubjectsError(f"{seen[key]} is already on the list.")
        seen[key] = name
        grades = sorted(set(item.get("grades") or []))
        if not grades or not set(grades) <= set(GRADES):
            raise SchoolSubjectsError(f"Choose at least one grade for {name}.")
        out.append({"name": name, "grades": grades})
    if len(out) > MAX_SUBJECTS:
        raise SchoolSubjectsError(f"A school can have at most {MAX_SUBJECTS} subjects.")
    for g in sorted(offered):
        if not any(g in s["grades"] for s in out):
            raise SchoolSubjectsError(f"Grade {g} needs at least one subject.")
    return out


def listed_name(stored: Optional[list], subject: Any,
                grade: Optional[int] = None) -> Optional[str]:
    """The list's spelling of `subject` (for `grade`, if given), else None."""
    if not isinstance(subject, str) or not subject.strip():
        return None
    key = subject_key(subject)
    for s in school_subjects(stored):
        if subject_key(s["name"]) == key and (grade is None or grade in s["grades"]):
            return s["name"]
    return None


async def stored_subjects(db: AsyncSession, school_id: Optional[int]) -> Optional[list]:
    if school_id is None:
        return None
    return (await db.execute(
        select(School.subjects).where(School.id == school_id)
    )).scalar_one_or_none()


async def require_subject(db: AsyncSession, school_id: Optional[int],
                          grade: int, subject: Optional[str]) -> str:
    """The list's spelling of `subject`, or 422 when that grade doesn't study it."""
    name = listed_name(await stored_subjects(db, school_id), subject, grade)
    if name is None:
        typed = " ".join((subject or "").split())[:MAX_NAME]
        raise HTTPException(status_code=422, detail=(
            f"{typed} isn't one of your school's Grade {grade} subjects. "
            "Your admin sets the list." if typed else "Choose a subject."))
    return name


def checked_teachable(stored: Optional[list], subjects: Optional[List[str]],
                      keep: Iterable[str] = ()) -> List[str]:
    """A teacher's subjects, from the school's list and once each. Names in
    `keep` (already on the profile) stay as they are."""
    kept = set(keep)
    out: List[str] = []
    for raw in subjects or []:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("A subject name is blank.")
        name = listed_name(stored, raw) or (raw if raw in kept else None)
        if name is None:
            raise ValueError(f"Unknown subject: {raw[:MAX_NAME]}. It isn't on the school's list.")
        if name not in out:
            out.append(name)
    return out
