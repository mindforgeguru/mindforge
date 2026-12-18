"""Remove characters from staff-typed text that draw nothing or flip its
direction (QA 2026-12-13).

A title pasted as only a zero-width space or a right-to-left override
(U+202E) was stored and showed blank; an override inside a message made the
rest of it read backwards. Bios had this since 2026-12-02; announcements,
homework, timetable subjects and other titles did not.

Deliberately narrower than `username_identity.is_invisible`: characters that
are merely unassigned in this Python's Unicode tables (14.0) are kept, since
newer emoji (🫨, Unicode 15) are "unassigned" here and were being deleted.
"""
import re
import unicodedata

# Indic spellings and emoji sequences need these.
_KEEP = {"‌", "‍", "︎", "️"}
# Fillers that render as nothing but aren't format characters.
_BLANKS = {"͏", "ᅟ", "ᅠ", "ㅤ", "ﾠ", "⠀"}


def _drop(ch: str) -> bool:
    if ch == "\n" or ch in _KEEP:
        return False
    return unicodedata.category(ch) in ("Cc", "Cf", "Cs") or ch in _BLANKS


def clean_text(text: str) -> str:
    """Plain line breaks and spaces for CR/LF and tabs; drop invisible and
    direction-control characters. Trimming and length checks stay with the
    caller's own constraints."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    return "".join(ch for ch in text if not _drop(ch))


def clean_if_text(v):
    """For a BeforeValidator: clean strings, pass anything else through to the
    type check."""
    return clean_text(v) if isinstance(v, str) else v


# What Postgres can't store in text or JSON: NUL, and half of a surrogate pair
# (an emoji cut in two).
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def drop_unstorable(v):
    """Drop only the characters Postgres can't store, at any depth of a JSON
    value, keys included. Everything else is kept as typed."""
    if isinstance(v, str):
        return _UNSTORABLE.sub("", v)
    if isinstance(v, dict):
        return {drop_unstorable(k): drop_unstorable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [drop_unstorable(x) for x in v]
    return v
