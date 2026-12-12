"""Staff-typed titles, messages and subjects drop invisible and
direction-control characters (QA 2026-12-13)."""

import pytest
from pydantic import BaseModel, ValidationError

from app.core.text_clean import clean_text
from app.schemas.bounds import OptionalSubject, Required, Subject, Text


class Form(BaseModel):
    title: Required(5)
    note: Text(3) = ""
    subject: Subject(100) = "Maths"
    slot_subject: OptionalSubject(100) = ""


def test_invisible_only_title_is_refused_as_empty():
    with pytest.raises(ValidationError) as e:
        Form(title="​‮")
    assert e.value.errors()[0]["type"] == "string_too_short"


def test_direction_override_is_removed_from_text():
    assert clean_text("Exam on ‮Monday") == "Exam on Monday"


def test_limits_count_the_cleaned_text():
    assert Form(title="ab​cd​​").title == "abcd"
    assert Form(title="ok", note="a​bc").note == "abc"


def test_subject_still_canonical_after_cleaning():
    assert Form(title="ok", subject="maths​").subject == "Mathematics"
    assert Form(title="ok", slot_subject="​").slot_subject == ""


def test_indic_joiners_and_new_emoji_are_kept():
    text = "क्‍ष \U0001FAE8 \U0001F468‍\U0001F469‍\U0001F467 ❤️"
    assert clean_text(text) == text


def test_line_breaks_kept_tabs_and_crlf_normalised():
    assert clean_text("a\r\nb\tc\nd") == "a\nb c\nd"
