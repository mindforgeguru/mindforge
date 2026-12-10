"""A paper's total marks, from the questions it actually has.

An offline paper's total was worked out from the counts the teacher asked
for, not the questions the AI returned, so a short reply printed a "Total
Marks" its sections didn't add up to. Editing any question then re-summed
every question, choice questions included, so a paper made as 6 marks of
short answers ("attempt any 3 of 4") became 8 after fixing a typo (found
2026-12-10).

Short- and long-answer sections with more than one question are printed as
"Attempt any n-1 of n" (pdf_service), so one question's marks in each don't
count towards the total.
"""
from typing import Any, Dict, Iterable

_CHOICE_SECTIONS = ("short_answer", "long_answer")


def _marks(q: Dict[str, Any]) -> float:
    try:
        return float(q.get("marks", 1))
    except (TypeError, ValueError):
        return 1.0


def paper_total(questions: Iterable[Dict[str, Any]], *, offline: bool) -> float:
    qs = list(questions or [])
    total = sum(_marks(q) for q in qs)
    if offline:
        for section in _CHOICE_SECTIONS:
            in_section = [_marks(q) for q in qs
                          if str(q.get("type", "")).lower() == section]
            if len(in_section) > 1:
                total -= max(in_section)
    return total
