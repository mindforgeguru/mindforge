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
"""
import re
from typing import List, Optional, Tuple

_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _numbers(text: str) -> List[Tuple[float, int]]:
    """(value, decimal places) for each number, with 1,200-style commas removed."""
    out = []
    for m in _NUMBER.finditer(_THOUSANDS.sub("", text or "")):
        s = m.group()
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
