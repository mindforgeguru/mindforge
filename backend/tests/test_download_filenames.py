"""Download filenames from user text can't break the header (GET fuzz 2026-12-12).

A Hindi username made that student's ledger a 500; a Hindi or emoji test title
did the same to the paper and answer key (headers are Latin-1).
"""

from urllib.parse import unquote

import pytest

from app.core.downloads import attachment


def _latin1_ok(value):
    value.encode("latin-1")
    return True


def test_plain_name_unchanged():
    assert attachment("pending_fees_2026_27.pdf") == 'attachment; filename="pending_fees_2026_27.pdf"'


@pytest.mark.parametrize("name", [
    "ledger_रवि_कुमार_2026_27.pdf",
    'गणित_परीक्षा_—_"अध्याय_4"_test.pdf',
    "quiz_🙂_answer_key.pdf",
])
def test_non_latin_name_has_ascii_fallback_and_utf8_original(name):
    v = attachment(name)
    assert _latin1_ok(v)
    fallback = v.split('filename="', 1)[1].split('"', 1)[0]
    assert fallback.isascii() and fallback.endswith(".pdf") and '"' not in fallback
    assert unquote(v.split("filename*=UTF-8''", 1)[1]) == name


def test_header_injection_characters_removed():
    v = attachment('a"\r\nSet-Cookie: x=1.pdf')
    assert "\r" not in v and "\n" not in v
    assert v.count('"') == 2


def test_all_non_ascii_stem_still_has_a_name():
    v = attachment("रवि.pdf")
    assert 'filename="download.pdf"' in v


def test_fallback_collapses_runs():
    assert 'filename="ledger_2026_27.pdf"' in attachment("ledger_रवि_कुमार_2026_27.pdf")
