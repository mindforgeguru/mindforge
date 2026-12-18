"""
Content-based validation for document uploads.

Images have been validated by magic bytes since `upload_utils.py` was written.
Documents were not: the PDF path in `presentations.py` accepted anything whose
`content_type` header or filename looked right, and the knowledge-base path in
`database_router.py` checked neither. Both are header/filename claims made by
the client, so neither survives a caller that simply lies.

These tests pin the behaviour of `validate_document`, which decides from the
bytes.
"""

import pytest
from fastapi import HTTPException

from app.core.upload_utils import validate_document


def _pdf(password: str = "") -> bytes:
    """A real one-page PDF; a header alone no longer passes, since the PDF is
    opened to refuse locked or empty files (J-19)."""
    import fitz

    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Chapter 4: Linear Equations")
    kwargs = {}
    if password:
        kwargs = dict(encryption=fitz.PDF_ENCRYPT_AES_256,
                      user_pw=password, owner_pw=password + "-owner")
    data = doc.tobytes(**kwargs)
    doc.close()
    return data


# A real OOXML deck is a ZIP, so its first four bytes are the local-file-header
# signature.
PDF_BYTES = _pdf()
ZIP_BYTES = b"PK\x03\x04" + b"\x00" * 26


def _image(fmt: str) -> bytes:
    """A real picture; a header alone no longer passes (QA 2026-12-18)."""
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.effect_noise((400, 300), 60).convert("RGB").save(buf, fmt)
    return buf.getvalue()


PNG_BYTES = _image("PNG")
JPEG_BYTES = _image("JPEG")


class TestAcceptsGenuineFiles:
    def test_accepts_pdf(self):
        assert validate_document(PDF_BYTES, "chapter.pdf", {"pdf"}) == "pdf"

    def test_accepts_zip_container_when_pptx_allowed(self):
        assert validate_document(ZIP_BYTES, "deck.pptx", {"pptx"}) == "pptx"

    def test_accepts_image_when_images_allowed(self):
        # The knowledge base takes scanned answer sheets as images as well as
        # PDFs, so the same validator has to cover both.
        assert validate_document(PNG_BYTES, "scan.png", {"pdf", "png", "jpg"}) == "png"
        assert validate_document(JPEG_BYTES, "scan.jpg", {"pdf", "png", "jpg"}) == "jpg"

    def test_extension_does_not_have_to_match_content(self):
        # Content decides. A PDF named .txt is still a PDF, and the caller asked
        # for PDFs, so this is fine — the filename is not evidence either way.
        assert validate_document(PDF_BYTES, "chapter.txt", {"pdf"}) == "pdf"


class TestRejectsSpoofedFiles:
    def test_rejects_executable_renamed_to_pdf(self):
        # The case the old header check could not catch: correct extension,
        # correct content_type, wrong bytes.
        payload = b"\x7fELF\x02\x01\x01" + b"\x00" * 32
        with pytest.raises(HTTPException) as exc:
            validate_document(payload, "invoice.pdf", {"pdf"})
        assert exc.value.status_code == 415

    def test_rejects_script_renamed_to_pdf(self):
        payload = b"#!/bin/sh\nrm -rf /\n"
        with pytest.raises(HTTPException) as exc:
            validate_document(payload, "notes.pdf", {"pdf"})
        assert exc.value.status_code == 415

    def test_rejects_type_that_is_real_but_not_allowed(self):
        # A genuine PNG offered where only PDFs are accepted.
        with pytest.raises(HTTPException) as exc:
            validate_document(PNG_BYTES, "x.pdf", {"pdf"})
        assert exc.value.status_code == 415

    def test_rejects_empty_body(self):
        with pytest.raises(HTTPException) as exc:
            validate_document(b"", "empty.pdf", {"pdf"})
        assert exc.value.status_code == 422

    def test_rejects_body_too_short_to_identify(self):
        with pytest.raises(HTTPException) as exc:
            validate_document(b"%P", "truncated.pdf", {"pdf"})
        assert exc.value.status_code == 415


class TestErrorsAreActionable:
    def test_message_names_what_was_expected(self):
        with pytest.raises(HTTPException) as exc:
            validate_document(b"\x7fELF\x02" + b"\x00" * 32, "x.pdf", {"pdf"})
        # The uploader needs to know what to do differently, so the allowed
        # types belong in the message. No stack detail, no echo of the bytes.
        assert "PDF" in exc.value.detail
        assert "ELF" not in exc.value.detail

    def test_message_does_not_leak_the_filename_back(self):
        # Filenames are attacker-controlled; echoing one into a response body
        # invites reflection games in whatever renders the error.
        nasty = "<script>alert(1)</script>.pdf"
        with pytest.raises(HTTPException) as exc:
            validate_document(b"garbage-not-a-pdf-at-all", nasty, {"pdf"})
        assert "<script>" not in exc.value.detail


class TestRefusesUnreadablePdfs:
    """J-19: a locked chapter used to be stored and fail later in the AI job."""

    def test_password_protected_pdf_is_refused(self):
        with pytest.raises(HTTPException) as exc:
            validate_document(_pdf(password="s3cret"), "locked.pdf", {"pdf"})
        assert exc.value.status_code == 422
        assert "password-protected" in exc.value.detail

    def test_pdf_header_with_no_document_is_refused(self):
        with pytest.raises(HTTPException) as exc:
            validate_document(b"%PDF-1.7\n%garbage\n", "broken.pdf", {"pdf"})
        assert exc.value.status_code == 422
