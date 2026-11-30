import pytest
from fastapi import HTTPException

from app.core.upload_scope import checked_chapter, checked_subject


def test_subject_is_canonical_or_refused():
    assert checked_subject(" mathematics ") == "Mathematics"
    with pytest.raises(HTTPException) as e:
        checked_subject("Klingon")
    assert e.value.status_code == 422


def test_chapter_trimmed_and_bounded():
    assert checked_chapter("  Linear Equations ", 300) == "Linear Equations"
    for bad in ("", "   ", None, "x" * 301):
        with pytest.raises(HTTPException):
            checked_chapter(bad, 300)
