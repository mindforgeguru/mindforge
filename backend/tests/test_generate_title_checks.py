"""Test generation checks the title and chapter before the quota and the AI
call (QA 2026-12-13): a title over the 300-character column failed only after
the paid call, and the chapter is quoted about eight times in the prompt."""

import inspect

import pytest
from fastapi import HTTPException

from app.core.upload_scope import checked_chapter
from app.routers import teacher


def test_title_and_chapter_checks_come_before_the_quota_and_ai():
    src = inspect.getsource(teacher.generate_test)
    checks = src.index("Give the test a title.")
    assert checks < src.index("The chapter name must be at most 300 characters.")
    assert src.index("The chapter name must be at most 300 characters.") < src.index("rate_limit:ai_gen:test:")
    assert checks < src.index("TestGenerationParams(")
    assert "clean_text(title)" in src and "clean_text(chapter)" in src


def test_checked_chapter_drops_invisible_characters():
    assert checked_chapter("Ch​ 1‮", 300) == "Ch 1"
    with pytest.raises(HTTPException):
        checked_chapter("​", 300)
