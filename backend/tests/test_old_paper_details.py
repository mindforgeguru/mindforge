"""Hand-set old-paper details are cleaned like every chapter (QA 2026-12-17)."""
import pytest
from pydantic import ValidationError

from app.routers.database_router import OldTestPaperDetails


def test_chapter_drops_invisible_characters():
    assert OldTestPaperDetails(grade=9, subject="Mathematics", chapter="Ch 1​").chapter == "Ch 1"
    assert OldTestPaperDetails(grade=9, subject="Mathematics", chapter="​").chapter is None


def test_subject_any_case():
    assert OldTestPaperDetails(grade=9, subject="mathematics").subject == "Mathematics"
    with pytest.raises(ValidationError):
        OldTestPaperDetails(grade=9, subject="Klingon")
