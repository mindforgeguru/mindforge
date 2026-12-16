"""
Pydantic schemas for User and StudentProfile.
"""

import re
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.subjects import normalize_subject
from app.core.text_clean import clean_text
from app.core.username_identity import clean_username
from app.models.user import UserRole

VALID_SUBJECTS = {"economics", "computer", "ai"}


# Shared by sign-up and the admin's user editor. The editor used to save
# anything ("Astrology", "physics" beside "Physics", a blank), which then showed
# on the faculty lists and in the teacher's subject pickers.
def _check_additional_subjects(v: Optional[List[str]]) -> Optional[List[str]]:
    if v is not None:
        invalid = set(v) - VALID_SUBJECTS
        if invalid:
            raise ValueError(f"Invalid subjects: {invalid}. Allowed: {VALID_SUBJECTS}")
        # Once each: the admin's fee summary charged a repeated subject twice.
        v = list(dict.fromkeys(v))
    return v


def _check_teachable_subjects(v: Optional[List[str]], keep=()) -> Optional[List[str]]:
    # Was a pass-through: "Astrology" or the same subject 40 times was saved.
    # Known subjects are normalised ("maths" -> "Mathematics") and de-duplicated.
    # Names in `keep` (already on the profile) are allowed through unchanged.
    if v is None:
        return v
    out: List[str] = []
    for raw in v:
        canon = normalize_subject(raw)
        if canon is None:
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError("A subject name is blank.")
            if raw not in keep:
                raise ValueError(f"Unknown subject: {raw}.")
            canon = raw
        if canon not in out:
            out.append(canon)
    return out


def check_teachable_subjects_edit(v: List[str], current: Optional[List[str]]) -> List[str]:
    """The admin editor's check: new names must be real subjects."""
    return _check_teachable_subjects(v, keep=tuple(current or ()))


# ── MPIN strength ─────────────────────────────────────────────────────────────

def _is_weak_mpin(v: str) -> bool:
    """True if the MPIN is trivially guessable. Login still accepts any
    6-digit MPIN — we only reject weak MPINs at the SET boundary so legacy
    users with weak MPINs can still log in and change them."""
    if len(set(v)) == 1:                       # 000000, 111111, ... 999999
        return True
    digits = [int(c) for c in v]
    diffs = {b - a for a, b in zip(digits, digits[1:])}
    if diffs == {1} or diffs == {-1}:          # 123456, 234567, 654321, ...
        return True
    if v[:3] == v[3:]:                         # 123123, 456456, ...
        return True
    if v[:2] == v[2:4] == v[4:]:               # 121212, 343434, ...
        return True
    # Common typing-pattern PINs that don't fit a math rule above.
    if v in {"159753", "147258", "258369", "369258",
             "753951", "951357", "789456", "456789"}:
        return True
    return False


_WEAK_MPIN_MSG = (
    "MPIN is too easy to guess. Avoid all-same-digit (e.g. 000000), "
    "simple sequences (e.g. 123456), and repeated patterns (e.g. 121212)."
)


def _validate_mpin_format(v: str) -> str:
    """Shape only: 6 digits. Used at verification sites (login, current MPIN)."""
    # ASCII digits only: \d also took other scripts' digits (e.g. full-width
    # "１３５７９０"), which the app's keypad can never type, so the account
    # could not log in (QA 2026-12-16).
    if not re.fullmatch(r"[0-9]{6}", v):
        raise ValueError("MPIN must be exactly 6 digits.")
    return v


def _validate_strong_mpin(v: str) -> str:
    """Shape + weak-MPIN rejection. Used at SET sites (register, change, reset)."""
    _validate_mpin_format(v)
    if _is_weak_mpin(v):
        raise ValueError(_WEAK_MPIN_MSG)
    return v


# ── Auth / Registration ───────────────────────────────────────────────────────

def _check_phone(v: str) -> str:
    """Trimmed phone, or "" when blank; raises on anything else that isn't one."""
    v = v.strip()
    if not v:
        return v
    # The old pattern took any 7–20 of digits, spaces and + - ( ), so
    # "-------" or "+++++++" was a student's phone. Now: separators allowed, a
    # "+" only in front, and 7–15 digits (the international maximum). ASCII
    # digits only: \d also matched other scripts' digits, which can't be dialled
    # as typed.
    digits = re.sub(r"[\s\-\(\)]", "", v)
    if not re.fullmatch(r"\+?[0-9]{7,15}", digits) or len(v) > 20:
        raise ValueError("Enter a phone number with 7 to 15 digits.")
    return v


def _check_email(v: str) -> str:
    """Trimmed email, or "" when blank; raises on anything else that isn't one."""
    v = v.strip()
    # Bound length BEFORE the regex: caps input so the validator can
    # never be fed an oversized blob (ReDoS / CPU hygiene). 254 is the
    # RFC 5321 maximum length of an email address.
    if v and (len(v) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v)):
        raise ValueError("Invalid email address.")
    return v


class UserRegisterRequest(BaseModel):
    username: str
    mpin: str
    role: UserRole
    # The school the user is joining, chosen from the public picker. Optional on
    # the wire for backward-compatibility during rollout: when a deployment has
    # exactly one school the server resolves it automatically; with more than
    # one, it's required (400 otherwise).
    school_id: Optional[int] = None
    phone: Optional[str] = None                  # required for student/teacher; optional for parent
    email: Optional[str] = None                  # optional for all
    parent_username: Optional[str] = None        # student only
    # Required when role=student. Used to (a) auto-create the parent account if
    # parent_username doesn't exist yet, or (b) prove the student is authorized
    # to link to an existing parent. Never falls back to the student's own MPIN.
    parent_mpin: Optional[str] = None            # student only
    grade: Optional[int] = None                  # student only (8, 9, or 10)
    additional_subjects: Optional[List[str]] = None  # student only
    teachable_subjects: Optional[List[str]] = None   # teacher only

    @field_validator("role")
    @classmethod
    def restrict_self_register_role(cls, v: UserRole) -> UserRole:
        # Admin accounts are created via the seed script; parent accounts are
        # auto-created from a student's `parent_username` in the register
        # endpoint. Only student and teacher may self-register.
        if v not in (UserRole.student, UserRole.teacher):
            raise ValueError("Self-registration is only allowed for student or teacher accounts.")
        return v

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return _check_phone(v) or None
        return v

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return _check_email(v) or None
        return v

    @field_validator("mpin")
    @classmethod
    def validate_mpin(cls, v: str) -> str:
        return _validate_strong_mpin(v)

    @field_validator("parent_mpin")
    @classmethod
    def validate_parent_mpin(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        return _validate_strong_mpin(v)

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        return clean_username(v)

    @field_validator("grade")
    @classmethod
    def validate_grade(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in (8, 9, 10):
            raise ValueError("Grade must be 8, 9, or 10.")
        return v

    @field_validator("additional_subjects")
    @classmethod
    def validate_subjects(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return _check_additional_subjects(v)

    @field_validator("teachable_subjects")
    @classmethod
    def validate_teachable_subjects(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return _check_teachable_subjects(v)


class UserLoginRequest(BaseModel):
    username: str
    mpin: str
    # The school to authenticate against (usernames are unique per-school).
    # Optional for backward-compat: omitted → the server tries the platform
    # owner (school-less), then falls back to the sole school if only one
    # exists; with multiple schools a selection is required.
    school_id: Optional[int] = None
    # Second factor, admin/owner only and only once enrolled. Optional so the
    # first call can be made without it: the server answers 401 with
    # mfa_required so the client knows to prompt, rather than the client having
    # to know in advance which accounts are enrolled.
    mfa_code: Optional[str] = None
    # Fallback when the authenticator is gone. Single-use; see app.core.mfa.
    recovery_code: Optional[str] = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        if len(v) > 150:
            raise ValueError("Username too long.")
        if "\x00" in v:
            raise ValueError("Invalid characters in username.")
        return v

    @field_validator("mpin")
    @classmethod
    def validate_mpin(cls, v: str) -> str:
        # Shape only — legacy users with weak MPINs must still be able to log in
        # so they can change them.
        return _validate_mpin_format(v)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: UserRole
    user_id: int
    username: str
    # The user's school, echoed back so the client can brand the UI immediately
    # after login without a second round-trip. Both None for the platform owner.
    school_id: Optional[int] = None
    school_name: Optional[str] = None


class RefreshRequest(BaseModel):
    refresh_token: str


class RefreshResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


# ── User CRUD ─────────────────────────────────────────────────────────────────

class UserResponse(BaseModel):
    id: int
    username: str
    role: UserRole
    is_active: bool
    is_approved: bool
    created_at: datetime
    deleted_at: Optional[datetime] = None
    profile_pic_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None

    model_config = {"from_attributes": True}


class AdminMpinUpdate(BaseModel):
    current_mpin: str
    new_mpin: str

    @field_validator("current_mpin")
    @classmethod
    def validate_current_mpin(cls, v: str) -> str:
        # Shape only — the user is *proving* their existing MPIN; we don't
        # block weak values here or legacy weak-MPIN users couldn't change.
        return _validate_mpin_format(v)

    @field_validator("new_mpin")
    @classmethod
    def validate_new_mpin(cls, v: str) -> str:
        return _validate_strong_mpin(v)

    @model_validator(mode="after")
    def _new_differs(self):
        # "Changing" to the same MPIN was accepted and still rotated the
        # session — signing out the user's other devices for nothing.
        if self.new_mpin == self.current_mpin:
            raise ValueError("Choose a new MPIN different from your current one.")
        return self


class UserWithProfileResponse(UserResponse):
    """Extended response that includes student profile fields (grade, parent_user_id).
    Used only for the admin user-list endpoint where profiles are joined."""
    grade: Optional[int] = None
    parent_user_id: Optional[int] = None
    parent_username: Optional[str] = None
    student_username: Optional[str] = None  # parents only — username of linked student
    # Parents only — every linked student; a parent may have siblings.
    student_usernames: Optional[List[str]] = None
    teachable_subjects: Optional[List[str]] = None  # teachers only
    additional_subjects: Optional[List[str]] = None  # students only


class TeacherWithSubjectsResponse(UserResponse):
    """Extended response that includes teachable_subjects from TeacherProfile."""
    teachable_subjects: Optional[List[str]] = None


class UserUpdate(BaseModel):
    # Required: with Optional, {} or null reached the database as is_active=NULL
    # (NOT NULL violation, a 500) and was read as "deactivate" on the way.
    is_active: bool


class AdminUserEdit(BaseModel):
    """Fields admin can change on any user."""
    username: Optional[str] = None
    role: Optional[UserRole] = None    # change role
    grade: Optional[int] = None        # students only
    new_mpin: Optional[str] = None     # reset MPIN
    phone: Optional[str] = None        # any user
    email: Optional[str] = None        # any user
    parent_username: Optional[str] = None   # students only — link to parent account
    parent_mpin: Optional[str] = None       # students only — used when creating a new parent inline
    student_username: Optional[str] = None  # parents only — link to student account
    teachable_subjects: Optional[List[str]] = None  # teachers only
    additional_subjects: Optional[List[str]] = None  # students only

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = clean_username(v)
        return v

    @field_validator("grade")
    @classmethod
    def validate_grade(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in (8, 9, 10):
            raise ValueError("Grade must be 8, 9, or 10.")
        return v

    # teachable_subjects is checked in the router (edit_user): names already
    # on the teacher's profile from before subjects were checked are kept, since
    # the app's picker can't show them and sends them back on every save.

    @field_validator("additional_subjects")
    @classmethod
    def validate_additional_subjects(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return _check_additional_subjects(v)

    # A blank phone or email clears it, so "" is kept rather than made None.
    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return v if v is None else _check_phone(v)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        return v if v is None else _check_email(v)

    @field_validator("new_mpin")
    @classmethod
    def validate_mpin(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        return _validate_strong_mpin(v)

    @field_validator("parent_mpin")
    @classmethod
    def validate_parent_mpin(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        return _validate_strong_mpin(v)


# ── StudentProfile ────────────────────────────────────────────────────────────

class StudentProfileCreate(BaseModel):
    user_id: int
    grade: int
    parent_user_id: Optional[int] = None

    @field_validator("grade")
    @classmethod
    def validate_grade(cls, v: int) -> int:
        if v not in (8, 9, 10):
            raise ValueError("Grade must be 8, 9, or 10.")
        return v


class StudentProfileUpdate(BaseModel):
    grade: Optional[int] = None
    profile_pic_url: Optional[str] = None
    parent_user_id: Optional[int] = None

    @field_validator("grade")
    @classmethod
    def validate_grade(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in (8, 9, 10):
            raise ValueError("Grade must be 8, 9, or 10.")
        return v


class StudentProfileResponse(BaseModel):
    id: int
    user_id: int
    grade: int
    profile_pic_url: Optional[str] = None
    parent_user_id: Optional[int] = None
    additional_subjects: Optional[List[str]] = None

    model_config = {"from_attributes": True}


class MfaCodeRequest(BaseModel):
    """A 6-digit code from the authenticator app."""
    code: str


class MfaDisableRequest(BaseModel):
    """Turning MFA off re-authenticates: MPIN plus one of the two factors."""
    mpin: str
    code: Optional[str] = None
    recovery_code: Optional[str] = None


# Bodies that were read as a bare dict, where a number or a list in place of
# text was a 500.

class UsernameUpdate(BaseModel):
    username: str

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        return clean_username(v)


def clean_bio(text: Optional[str]) -> Optional[str]:
    """Text students and parents read on the Faculty page. Drops characters
    that draw nothing or flip the text direction (a bio of only zero-width
    spaces showed as a blank card), keeps line breaks but at most one empty
    line in a row, and turns a blank result into None (no bio)."""
    if text is None:
        return None
    # Shared with every staff-typed title and message (text_clean.py). It
    # keeps newer emoji, which `is_invisible` dropped as "unassigned".
    text = clean_text(text)
    lines = [line.rstrip() for line in text.split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return text or None


class BioUpdate(BaseModel):
    # Blank clears it. The admin's editor caps it at 500 as well; the cap is
    # checked after cleaning, so padding doesn't count against it.
    bio: Optional[str] = Field(None, max_length=500)

    @field_validator("bio", mode="before")
    @classmethod
    def _clean(cls, v):
        return clean_bio(v) if isinstance(v, str) else v


class FcmTokenUpdate(BaseModel):
    fcm_token: str = Field(min_length=1, max_length=512)
