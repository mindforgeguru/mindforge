"""Comparing typed answers without tripping on punctuation or spacing.

Fill-in-the-blank and one-word answers were compared character for character
after lower-casing, so "photosynthesis." (iOS adds the full stop on a double
space) scored 0 against "Photosynthesis", as did "mitochondria" against a key
of "Mitochondria.", a doubled space, and "carbon dioxide" against
"Carbon-dioxide" (found 2026-12-09).

Both sides are now lower-cased, apostrophes dropped ("newton's" = "newtons"),
any other character that isn't a letter, digit or combining mark turned into
a space, and runs of spaces collapsed. Marks are kept so Hindi and other
Indic answers keep their vowel signs. The app's review screen does the same
(lib/core/utils/answer_text.dart).
"""
import unicodedata

_APOSTROPHES = {"'", "’", "‘", "`"}


def normalize_answer(text: str) -> str:
    out = []
    for ch in str(text or "").lower():
        if ch in _APOSTROPHES:
            continue
        cat = unicodedata.category(ch)
        out.append(ch if cat[0] in ("L", "N", "M") else " ")
    return " ".join("".join(out).split())
