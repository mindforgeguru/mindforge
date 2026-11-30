"""Pydantic schemas for feedback reports."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class FeedbackCreate(BaseModel):
    message: str = Field(..., min_length=3, max_length=4000)

    @field_validator("message", mode="before")
    @classmethod
    def _trim(cls, v):
        # Spaces- or newlines-only passed min_length, then the handler's
        # strip() stored an empty report. Trim before the length check.
        return v.strip() if isinstance(v, str) else v
    app_version: Optional[str] = Field(None, max_length=40)
    route: Optional[str] = Field(None, max_length=200)


class FeedbackResponse(BaseModel):
    id: int
    user_id: Optional[int]
    username: Optional[str]
    role: Optional[str]
    app_version: Optional[str]
    route: Optional[str]
    message: str
    resolved: bool
    created_at: datetime
    resolved_at: Optional[datetime]

    model_config = {"from_attributes": True}


class OwnerFeedbackResponse(FeedbackResponse):
    """A report as the platform owner sees it: across schools, so it says which."""
    school_id: Optional[int] = None
    school_name: Optional[str] = None
