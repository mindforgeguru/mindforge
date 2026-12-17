"""Period-log notes drop invisible characters, like every typed note (QA 2026-12-17)."""
import pytest
from pydantic import ValidationError

from app.schemas.presentation import PresentationPeriodLogCreate, PresentationPeriodLogPatch


def test_invisible_only_notes_become_empty():
    assert PresentationPeriodLogPatch(notes="​​").notes == ""
    assert PresentationPeriodLogPatch(notes="ok ‮note").notes == "ok note"


def test_notes_limit_still_applies():
    with pytest.raises(ValidationError):
        PresentationPeriodLogPatch(notes="n" * 1001)
    assert PresentationPeriodLogPatch().notes is None


def test_create_cleans_notes_too():
    from app.core.school_time import school_today
    log = PresentationPeriodLogCreate(period_date=school_today(), slides_covered_to=3,
                                      notes="​hi")
    assert log.notes == "hi"
