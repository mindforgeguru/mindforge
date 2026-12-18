"""Page limits on what is sent to Claude (QA 2026-12-18)."""
import asyncio
import functools

import fitz
import pytest
from fastapi import HTTPException

from app.core import ai_files
from app.core.ai_files import first_pages, fit_test_sources, page_count
from app.core.upload_utils import validate_document


@functools.lru_cache
def pdf(pages):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"Page {i + 1}")
    return doc.tobytes()


def test_a_chapter_of_100_pages_passes_and_a_book_is_refused():
    assert validate_document(pdf(100), "c.pdf", {"pdf"}) == "pdf"
    with pytest.raises(HTTPException) as e:
        validate_document(pdf(101), "c.pdf", {"pdf"})
    assert e.value.status_code == 422
    assert "101 pages" in e.value.detail and "100" in e.value.detail


def test_first_pages():
    cut = first_pages(pdf(40), "pdf")
    assert page_count(cut, "pdf") == ai_files.SCAN_PAGES
    with fitz.open(stream=cut, filetype="pdf") as d:
        assert "Page 1" in d[0].get_text()
    assert first_pages(pdf(3), "pdf") == pdf(3)
    assert first_pages(b"photo", "jpg") == b"photo"
    # Can't be opened here: left for Claude to judge, as before.
    assert first_pages(b"%PDF", "pdf") == b"%PDF" and page_count(b"%PDF", "pdf") == 1


def test_chapters_come_first_and_whole_papers_fill_what_is_left():
    ch, big, small = (pdf(90), "pdf"), (pdf(80), "pdf"), (pdf(10), "pdf")
    assert fit_test_sources([ch], [big, small, (b"x", "jpg")]) == (
        [ch], [small, (b"x", "jpg")], 1)
    assert fit_test_sources([ch, ch], []) == ([ch], [], 1)
    # One chapter at the upload limit always fits.
    assert ai_files.MAX_PDF_PAGES <= ai_files.MAX_TEST_PAGES <= 600


def test_the_quick_scan_sends_only_the_first_pages(monkeypatch):
    from app.services import ai_service
    sent = {}

    async def fake(data, ext, prompt, max_tokens):
        sent["pages"] = page_count(data, ext)
        return '{"grade": 9}'

    monkeypatch.setattr(ai_service.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(ai_service, "_claude_scan", fake)
    out = asyncio.run(ai_service.scan_document_metadata(pdf(40), "pdf"))
    assert out == {"grade": 9} and sent["pages"] == ai_files.SCAN_PAGES


def test_a_too_long_chapter_gives_its_own_reason():
    from app.services.presentation_service import ChapterTooLong, _friendly_failure_reason
    msg = ai_files.too_long_message(400, "The chapter PDF")
    assert _friendly_failure_reason(ChapterTooLong(msg)) == msg
