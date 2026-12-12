"""Content-Disposition for downloads whose names come from user text.

HTTP headers are Latin-1. Report and paper filenames are built from a username
or a test title, and both may be Hindi (or carry an emoji or a quote), so the
header could not be encoded: the student ledger, test paper and answer key were
a 500 for any such name (GET fuzz, 2026-12-12). RFC 6266: send an ASCII
`filename` every client understands and the real name as `filename*` (UTF-8).
"""

import re
import unicodedata
from urllib.parse import quote

_UNSAFE = re.compile(r'[^A-Za-z0-9._-]+')


def _ascii_fallback(name: str) -> str:
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode()
    stem = re.sub(r"_+", "_", _UNSAFE.sub("_", stem)).strip("._") or "download"
    ext = _UNSAFE.sub("", ext)
    return f"{stem}.{ext}" if ext else stem


def attachment(filename: str) -> str:
    """The Content-Disposition value for `filename`, safe for any characters."""
    # Control characters (and the CR/LF a header injection needs) never belong.
    clean = "".join(ch for ch in filename if unicodedata.category(ch)[0] != "C")
    fallback = _ascii_fallback(clean)
    if clean == fallback:
        return f'attachment; filename="{fallback}"'
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(clean, safe='')}"
