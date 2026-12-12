"""Slide body and notes are bounded (QA 2026-12-12: 200,000 characters was
accepted, then sent to every teacher and to the AI)."""

import pytest
from pydantic import ValidationError

from app.schemas.presentation import (
    SLIDE_BODY_MAX, SLIDE_NOTES_MAX, PresentationSlidePatch,
)


def test_ordinary_slide_text_is_kept():
    p = PresentationSlidePatch(body_md="- point\n" * 100, speaker_notes="say this")
    assert p.body_md.startswith("- point")


@pytest.mark.parametrize("field,limit", [("body_md", SLIDE_BODY_MAX),
                                         ("speaker_notes", SLIDE_NOTES_MAX)])
def test_text_over_the_limit_is_refused(field, limit):
    PresentationSlidePatch(**{field: "x" * limit})
    with pytest.raises(ValidationError):
        PresentationSlidePatch(**{field: "x" * (limit + 1)})
