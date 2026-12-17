"""A paper's total marks, from the questions it actually has.

An offline paper's total was worked out from the counts the teacher asked
for, not the questions the AI returned, so a short reply printed a "Total
Marks" its sections didn't add up to. Editing any question then re-summed
every question, choice questions included, so a paper made as 6 marks of
short answers ("attempt any 3 of 4") became 8 after fixing a typo (found
2026-12-10).

Short- and long-answer sections are printed as "Attempt any k of n"
(core/paper_choices), so the spare questions' marks don't count towards the
total. The total is the most a student can score: the k highest-marked
questions count. (Until 2026-12-17 the highest-marked spares were left out
instead; with unequal marks, from an edit or the teacher's instructions, a
student who chose the 6-mark question could score above the paper's total,
and marks entry refused it.)
"""
from typing import Any, Dict, Iterable, Optional

from app.core.paper_choices import CHOICE_SECTIONS, attempt_count


def _marks(q: Dict[str, Any]) -> float:
    try:
        return float(q.get("marks", 1))
    except (TypeError, ValueError):
        return 1.0


def paper_total(questions: Iterable[Dict[str, Any]], *, offline: bool,
                choices: Optional[Dict[str, Any]] = None) -> float:
    qs = list(questions or [])
    total = sum(_marks(q) for q in qs)
    if offline:
        for section in CHOICE_SECTIONS:
            in_section = sorted(_marks(q) for q in qs
                                if str(q.get("type", "")).lower() == section)
            spare = len(in_section) - attempt_count(section, len(in_section), choices)
            total -= sum(in_section[:spare])
    return total
