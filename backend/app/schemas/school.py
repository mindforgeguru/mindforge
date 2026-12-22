"""Pydantic schemas for schools."""

import re
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator

from app.core.username_identity import clean_username, has_hidden_characters
from app.schemas.bounds import Text

from app.schemas.user import _check_email, _check_phone, _validate_strong_mpin


def _clean_school_name(v: str) -> str:
    # Spaces and line breaks collapse: the login picker shows one line.
    v = " ".join(v.split())
    if len(v) < 2 or len(v) > 200:
        raise ValueError("School name must be 2–200 characters.")
    if has_hidden_characters(v):
        raise ValueError("School name contains hidden characters. Please type it again.")
    return v


class SchoolPublic(BaseModel):
    """Minimal, non-sensitive school info exposed on the unauthenticated
    login/registration picker. Deliberately excludes contact/subscription
    fields — only what's needed to identify and brand a school."""
    id: int
    name: str
    slug: str
    logo_url: Optional[str] = None
    # Shown so registration only offers grades the school teaches (#5).
    grades_offered: List[int] = [8, 9, 10]
    # The exam board the AI writes for (ICSE or CBSE).
    board: str = "ICSE"
    # What each subject picker lists; a teacher signing up needs it too.
    subjects: List[dict] = []

    model_config = {"from_attributes": True}

    @field_validator("subjects", mode="before")
    @classmethod
    def _or_the_apps_list(cls, v):
        from app.core.school_subjects import school_subjects
        return school_subjects(v)


# ── Owner console ─────────────────────────────────────────────────────────────

class SchoolOwnerResponse(BaseModel):
    """Full school record for the owner console, with per-role user counts."""
    id: int
    name: str
    slug: str
    logo_url: Optional[Text(500)] = None
    address: Optional[Text(500)] = None
    contact_email: Optional[Text(255)] = None
    contact_phone: Optional[Text(20)] = None
    is_active: bool
    subscription_status: str
    subscription_plan: Optional[Text(50)] = None
    created_at: datetime
    admin_count: int = 0
    teacher_count: int = 0
    student_count: int = 0
    parent_count: int = 0

    model_config = {"from_attributes": True}


class SchoolCreate(BaseModel):
    name: str
    slug: Optional[str] = None  # auto-derived from name when omitted
    logo_url: Optional[Text(500)] = None
    address: Optional[Text(500)] = None
    contact_email: Optional[Text(255)] = None
    contact_phone: Optional[Text(20)] = None
    subscription_plan: Optional[Text(50)] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _clean_school_name(v)

    # "not an email" was saved and shown nowhere (QA 2026-12-20). Blank is kept
    # as "" so an edit can clear it.
    @field_validator("contact_email")
    @classmethod
    def validate_contact_email(cls, v: Optional[str]) -> Optional[str]:
        return v if v is None else _check_email(v)

    @field_validator("contact_phone")
    @classmethod
    def validate_contact_phone(cls, v: Optional[str]) -> Optional[str]:
        return v if v is None else _check_phone(v)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip().lower()
        if v and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", v):
            raise ValueError("Slug may contain lowercase letters, numbers and hyphens only.")
        # schools.slug is VARCHAR(80): a longer slug reached the database and
        # came back as a 500 (2026-12-17).
        if len(v) > 80:
            raise ValueError("Slug must be at most 80 characters.")
        return v or None


class SchoolUpdate(BaseModel):
    name: Optional[str] = None
    logo_url: Optional[Text(500)] = None
    address: Optional[Text(500)] = None
    contact_email: Optional[Text(255)] = None
    contact_phone: Optional[Text(20)] = None
    is_active: Optional[bool] = None
    subscription_status: Optional[Text(30)] = None
    subscription_plan: Optional[Text(50)] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        return _clean_school_name(v)

    @field_validator("contact_email")
    @classmethod
    def validate_contact_email(cls, v: Optional[str]) -> Optional[str]:
        return v if v is None else _check_email(v)

    @field_validator("contact_phone")
    @classmethod
    def validate_contact_phone(cls, v: Optional[str]) -> Optional[str]:
        return v if v is None else _check_phone(v)


class SchoolAdminCreate(BaseModel):
    """Provision a school's first (or additional) admin account."""
    username: str
    mpin: str

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        return clean_username(v)

    @field_validator("mpin")
    @classmethod
    def validate_mpin(cls, v: str) -> str:
        return _validate_strong_mpin(v)
