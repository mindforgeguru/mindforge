"""Checks on an upload's subject and chapter, run before anything is stored.

Upload routes took these as raw form fields. An unknown subject went into the
library (and, for a chapter PDF, into paid AI generation), and a name longer
than its column failed only at the database insert — after the file had been
stored, and for presentations after the hourly AI quota was charged.
"""
from app.core.text_clean import clean_text
from typing import Optional

from fastapi import HTTPException

from app.core.subjects import normalize_subject


def checked_subject(subject: str) -> str:
    canonical = normalize_subject(subject)
    if canonical is None:
        raise HTTPException(status_code=422, detail="Choose one of the app's subjects.")
    return canonical


def checked_chapter(name: Optional[str], max_len: int) -> str:
    # Invisible and direction characters dropped, as in every typed title.
    name = clean_text(name or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Enter the chapter name.")
    if len(name) > max_len:
        raise HTTPException(
            status_code=422,
            detail=f"The chapter name must be at most {max_len} characters.")
    return name
