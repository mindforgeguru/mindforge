"""Report headings need a line height above their font size. The 24 pt school
name inherited a smaller one, so the rule cut through it on every report and a
long name overlapped itself (QA 2026-12-20)."""
from app.services import pdf_service


def test_headings_have_room_for_their_letters():
    styles = pdf_service._get_styles()
    for name in ("brand_title", "test_title"):
        assert styles[name].leading >= styles[name].fontSize * 1.2, name
