import pytest
from fastapi import HTTPException

from app.core.upload_scope import checked_chapter


def test_chapter_trimmed_and_bounded():
    assert checked_chapter("  Linear Equations ", 300) == "Linear Equations"
    for bad in ("", "   ", None, "x" * 301):
        with pytest.raises(HTTPException):
            checked_chapter(bad, 300)
