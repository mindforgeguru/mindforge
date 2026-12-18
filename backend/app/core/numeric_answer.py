"""Marking a numerical answer by its number, not its words.

Numerical answers were marked like one-word answers: half the key's words had
to appear. A key like "20 m/s" is two words, so the unit alone, or a wrong
number with the right unit ("21 m/s"), got full marks, while the right answer
written without a space ("20m/s") got none (found 2026-12-09).

Now the numbers decide. Every number in the key must appear in the answer, the
answer's first number must be the key's first (so listing guesses doesn't
help), and units are ignored. Two numbers agree when they're equal to the
precision of the less precise one: 9.81 matches a key of 9.8, and 0.33
matches 0.333. The app's review screen mirrors this
(test_review_screen.dart, numericAnswerIsCorrect).

2026-12-13: Indian grouping is read as one number ("1,00,000" was 1, so a
correct answer in lakhs scored 0), a leading point is kept (".5" was 5), and
a typed minus sign (−, U+2212) or dash counts as minus. A unit's power is
not a number to match: "9.8" was wrong against a key of "9.8 m/s^2" (but right
against "9.8 m/s²"), so "^2" after a letter, and a bare 1-3 right after m, cm,
mm, km, s, g or kg ("cm2", "m/s2"), are dropped. "10^23" is kept. A fraction
("1/2", "2/4", a mixed "2 1/2") is read as its exact value, so it matches 0.5
or 5/2 (a key of "1/2" was read as the numbers 1 and 2).
"""
import re
from typing import List, Optional, Tuple

# 1,200 / 1,000,000 / Indian 1,00,000 and 10,50,000: digit groups ending in
# three, each before it two (Indian) or three (Western). "1,2,3" stays a list.
_GROUPED = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{2})*(?:,\d{3})+(?![\d]|,\d)")
_NUMBER = re.compile(r"-?(?:\d+(?:\.\d+)?|(?<![\w.])\.\d+)")
_CARET_POWER = re.compile(r"(?<=[^\W\d_])\s*\^\s*-?\d+")
_BARE_POWER = re.compile(r"(?<![^\W\d_])(km|cm|mm|kg|m|s|g)-?[1-3](?![\d.])")
_MIXED = re.compile(r"(?<![\d.,/])(-?)(\d+)\s+(\d+)\s*/\s*(\d+)(?![\d.,/])")
_FRACTION = re.compile(r"(?<![\d.,/])(-?\d+)\s*/\s*(\d+)(?![\d.,/])")
_RAISED = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
_TEN_POWER = re.compile(r"(?<!\d)10([⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+)")
_MINUS = str.maketrans({"\u2212": "-", "\u2013": "-", "\u2012": "-", "\ufe63": "-", "\uff0d": "-"})


def _exact(value: float) -> str:
    # Six places: precise enough to stand for the exact fraction.
    return f" {value:.6f} "


def _fraction_value(m: "re.Match") -> str:
    num, den = int(m.group(1)), int(m.group(2))
    return m.group() if den == 0 else _exact(num / den)


def _mixed_value(m: "re.Match") -> str:
    sign, whole, num, den = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
    if den == 0 or num >= den:
        return m.group()      # "3 7/2" isn't a mixed number: leave it be
    v = whole + num / den
    return _exact(-v if sign else v)


def _numbers(text: str) -> List[Tuple[float, int]]:
    """(value, decimal places) for each number, with grouping commas removed."""
    out = []
    # "10⁸" is "10^8": the raised digits weren't read at all, so 3 × 10¹¹ was
    # right for a key of 3 × 10⁸ (QA 2026-12-18).
    text = _TEN_POWER.sub(lambda m: "10^" + m.group(1).translate(_RAISED), text or "")
    text = text.translate(_MINUS)
    text = _BARE_POWER.sub(r"\1", _CARET_POWER.sub("", text))
    text = _GROUPED.sub(lambda m: m.group().replace(",", ""), text)
    text = _MIXED.sub(_mixed_value, text)
    text = _FRACTION.sub(_fraction_value, text)
    for m in _NUMBER.finditer(text):
        s = m.group()
        if s.startswith(".") or s.startswith("-."):
            s = s.replace(".", "0.", 1)
        out.append((float(s), len(s.split(".")[1]) if "." in s else 0))
    return out


def _agree(a: Tuple[float, int], b: Tuple[float, int]) -> bool:
    places = min(a[1], b[1])
    return abs(a[0] - b[0]) <= 0.5 * 10 ** (-places) + 1e-9


def numeric_answer_is_correct(student: str, key: str) -> Optional[bool]:
    """True/False when the key has a number to mark by; None when it has none
    (the caller falls back to word matching)."""
    want = _numbers(key)
    if not want:
        return None
    got = _numbers(student)
    if not got or not _agree(got[0], want[0]):
        return False
    return all(any(_agree(g, w) for g in got) for w in want)
