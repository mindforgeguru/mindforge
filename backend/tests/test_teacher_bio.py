"""Teacher bios shown on the Faculty page: invisible and direction-flipping
characters are dropped, line breaks are tidied, blank means no bio, and the
500 cap counts the cleaned text."""
import inspect

import pytest
from pydantic import ValidationError

from app.schemas.user import BioUpdate, clean_bio


@pytest.mark.parametrize("raw", ["​​​", "\n\n\n", "  \t ", "⁦⁩", ""])
def test_blank_or_invisible_bio_is_no_bio(raw):
    assert BioUpdate(bio=raw).bio is None


def test_direction_overrides_and_control_codes_are_dropped():
    assert clean_bio("‮gnp.exe") == "gnp.exe"
    assert clean_bio("Hi\x00there") == "Hithere"
    assert clean_bio("soft­hyphen") == "softhyphen"


def test_line_breaks_kept_but_tidied():
    assert clean_bio("Maths\r\nPhysics\rChem") == "Maths\nPhysics\nChem"
    assert clean_bio("One\n\n\n\n\nTwo  \n") == "One\n\nTwo"
    assert clean_bio("a\tb") == "a b"


def test_emoji_and_indic_text_survive():
    for text in ("👩‍🏫 Science", "❤️ teaching", "क्‍ष", "ગણિત શિક્ષક"):
        assert clean_bio(text) == text


def test_cap_counts_cleaned_text():
    assert BioUpdate(bio=" " * 495 + "Hello" + "​" * 20).bio == "Hello"
    assert len(BioUpdate(bio="a" * 500).bio) == 500
    with pytest.raises(ValidationError):
        BioUpdate(bio="a" * 501)


def test_both_editors_use_the_cleaned_value():
    from app.routers import admin, teacher
    for fn in (teacher.update_teacher_bio, admin.admin_update_teacher_bio):
        src = inspect.getsource(fn)
        assert 'payload.bio or ""' in src and ".strip()" not in src
