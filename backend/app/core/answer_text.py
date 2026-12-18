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

2026-12-13: text is first put in NFKC form, so the same letter typed two ways
matches ("é" as one character or as e + accent; a full-width "２"; "x²" and
"H₂O" against "x2" and "H2O"), and invisible format characters are dropped
instead of becoming spaces: a zero-width space split "mito​chondria" in two,
and a keyboard's joiner split Hindi conjuncts ("क्‍ष" vs "क्ष"), so correct
answers scored 0. The review now shows the server's own verdict per question.
"""
import re
import unicodedata

from app.core.quantity import read

_APOSTROPHES = {"'", "’", "‘", "`"}


def normalize_answer(text: str) -> str:
    out = []
    for ch in unicodedata.normalize("NFKC", str(text or "")).lower():
        if ch in _APOSTROPHES:
            continue
        cat = unicodedata.category(ch)
        if cat == "Cf":
            continue
        out.append(ch if cat[0] in ("L", "N", "M") else " ")
    return " ".join("".join(out).split())


# A true/false key written another way (QA 2026-12-13). The app always sends
# "True" or "False", so a key of "T", "Yes" or "गलत" made every tap wrong.
_TRUE = {"true", "t", "yes", "y", "correct", "right", "सही", "सत्य", "हाँ", "हां", "खरा", "बरोबर"}
_FALSE = {"false", "f", "no", "n", "incorrect", "wrong", "गलत", "ग़लत", "असत्य", "नहीं", "खोटा", "चूक"}


def true_false_value(text) -> "bool | None":
    """True / False for a true-or-false answer however it's written, or None."""
    if isinstance(text, bool):
        return text
    norm = normalize_answer(text)
    if norm in _TRUE:
        return True
    if norm in _FALSE:
        return False
    return None


# A blank's key that lists accepted answers (QA 2026-12-13): "Delhi / New
# Delhi" or "mitochondria or mitochondrion" scored "Delhi" 0. Split on " or "
# and on "/" between words; "1/2" stays one answer.


def key_parts(key) -> list:
    """The answers a key accepts, as written. "10^5 / 100000" and
    "one-sixth / 1/6" are two each; "1 / 2", "m/s" and "m / s" are one
    (QA 2026-12-18: typing "m" was right for a key of "m/s")."""
    text = str(key or "").strip()
    out = []
    for part in re.split(r"\s+or\s+", text, flags=re.IGNORECASE):
        sides = re.split(r"\s+/\s+", part)
        symbols = all(len(s) <= 4 and not s.isdigit() for s in sides) and read(part)
        if len(sides) > 1 and not symbols and not all(s.isdigit() for s in sides):
            out += sides
        elif read(part) is None and len(words := part.split("/")) > 1 and all(
                re.search(r"[^\W\d_]", w) for w in words):
            out += words
        else:
            out.append(part)
    return [p.strip() for p in out if p.strip()]


def key_alternatives(key) -> list:
    """The key itself, plus each alternative it lists, all normalised."""
    whole = normalize_answer(key)
    parts = key_parts(key)
    if len(parts) < 2:
        return [whole] if whole else []
    return [n for n in [whole] + [normalize_answer(p) for p in parts] if n]
