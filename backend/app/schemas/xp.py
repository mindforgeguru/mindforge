"""
Pydantic schemas for the XP & Level system.
"""

import re
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator, model_validator

from app.models.xp import XPReason

# "[sunrise_admin] " at the start of a manual adjustment stored before the
# admin's name was dropped from it. Usernames have no spaces.
_ADMIN_PREFIX = re.compile(r"^\[[^\]\s]+\]\s*")


class XPTransactionResponse(BaseModel):
    id: int
    student_id: int
    amount: int
    reason: XPReason
    reference_id: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def _hide_admin_name(self):
        """A manual adjustment is shown as "School admin: <reason>".

        These rows used to be stored as "[<admin username>] <reason>" and
        shown as is, which told every student their admin's login username,
        half of the admin's sign-in. New rows store the reason alone (the
        admin is in the audit log); older rows lose the prefix here."""
        # Idempotent: the row is validated again inside StudentXPDetails.
        if (self.reason == XPReason.MANUAL_ADJUSTMENT and self.description
                and not self.description.startswith("School admin")):
            reason = _ADMIN_PREFIX.sub("", self.description, count=1).strip()
            self.description = f"School admin: {reason}" if reason else "School admin"
        return self


class LevelInfo(BaseModel):
    level: int
    xp_required: int
    title: str

    model_config = {"from_attributes": True}


class StudentXPDetails(BaseModel):
    """Full XP snapshot used by the student dashboard."""
    student_id: int
    total_xp: int
    current_level: int
    current_level_title: str
    # XP earned within the current level (total_xp - current.xp_required)
    xp_into_level: int
    # XP needed to reach the next level (next.xp_required - current.xp_required).
    # None when the student has hit the level cap.
    xp_for_next_level: Optional[int]
    # Cumulative XP threshold for the next level. None if at cap.
    next_level_xp_required: Optional[int]
    next_level: Optional[int]
    next_level_title: Optional[str]
    # Cosmetic theme id the student has selected. Null → default theme.
    selected_theme: Optional[str] = None
    recent_transactions: List[XPTransactionResponse]


class ThemeInfo(BaseModel):
    """One row in the theme picker. Frontend resolves theme_id → palette."""
    theme_id: str
    unlock_level: int
    unlocked: bool
    selected: bool


class ThemeListResponse(BaseModel):
    selected_theme: Optional[str] = None
    themes: List[ThemeInfo]


class ThemeSelectRequest(BaseModel):
    # Empty/null clears the selection (= use default theme). Non-empty must
    # match an unlocked theme — validated server-side.
    theme_id: Optional[str] = None


class LeaderboardEntry(BaseModel):
    """Public-safe leaderboard row — no transaction details."""
    student_id: int
    username: str
    profile_pic_url: Optional[str] = None
    grade: int
    total_xp: int
    current_level: int
    rank: int


class LeaderboardResponse(BaseModel):
    scope: str  # "class" | "grade" | "school"
    entries: List[LeaderboardEntry]
    # The viewing student's own row, even when it falls below `limit`.
    me: Optional[LeaderboardEntry] = None


MAX_MANUAL_XP = 10_000


class XPAdjustmentRequest(BaseModel):
    """Admin-only manual award/deduction."""
    student_id: int
    amount: int  # may be negative
    reason: str  # mandatory free-text reason — stored in description

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: int) -> int:
        if v == 0:
            raise ValueError("Amount must be non-zero.")
        # Normal awards are at most 120 XP; an unbounded amount let a typo
        # (2,000,000) jump a student to level 50, and a huge one reached the
        # database as a generic "out of range" error.
        if abs(v) > MAX_MANUAL_XP:
            raise ValueError(f"Adjust by at most {MAX_MANUAL_XP:,} XP at a time.")
        return v

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Reason is required.")
        if len(v) > 300:
            raise ValueError("Reason must be ≤ 300 characters.")
        return v
