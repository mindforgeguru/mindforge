"""Choice sections on an offline paper (the question-paper skill's Rule 1).

The teacher's count for short and long answers is how many a student
ATTEMPTS; the paper offers spares: short answers "attempt any n of n+1",
long answers "attempt any n of n+2". The test row stores the attempt counts
(``Test.choices``) so editing questions keeps the rule. Papers made before
that have none and keep the old rule: one spare per section.
"""
from typing import Any, Dict, List, Optional

CHOICE_SECTIONS = ("short_answer", "long_answer")
SPARES = {"short_answer": 1, "long_answer": 2}


def is_offline(params: Any) -> bool:
    tt = getattr(params, "test_type", None)
    return getattr(tt, "value", tt) == "offline"


def generated_count(section: str, attempt: int) -> int:
    """How many questions to write so the student can choose `attempt`."""
    return attempt + SPARES.get(section, 0) if attempt > 0 else 0


def paper_choices(params: Any, questions: Optional[List[Dict[str, Any]]] = None
                  ) -> Optional[Dict[str, int]]:
    """The attempt counts to store on a newly generated offline test.

    From the teacher's counts, unless the AI followed the teacher's special
    instructions to a different choice ("attempt any 4 of 6"): it marks each
    question of such a section with "attempt_any", which wins and is then
    removed from the stored questions.
    """
    if not is_offline(params):
        for q in questions or []:
            q.pop("attempt_any", None)
        return None
    counts = {
        "short_answer": int(getattr(params, "short_answer_count", 0) or 0),
        "long_answer": int(getattr(params, "long_answer_count", 0) or 0),
    }
    asked: Dict[str, List[Any]] = {section: [] for section in CHOICE_SECTIONS}
    for q in questions or []:
        value = q.pop("attempt_any", None)
        q_type = str(q.get("type", "")).lower()
        if q_type in asked and value is not None:
            asked[q_type].append(value)
    for section, values in asked.items():
        try:
            n = 0 if not values or isinstance(values[0], bool) else int(values[0])
        except (TypeError, ValueError):
            n = 0
        if n > 0:
            counts[section] = n
    # A section the form didn't ask for (the teacher's instructions did) and
    # the AI gave no "attempt_any": the skill's own n of n+spare, not the
    # one-spare rule kept for papers made before choices were stored.
    for section in CHOICE_SECTIONS:
        have = sum(1 for q in questions or []
                   if str(q.get("type", "")).lower() == section)
        if have and counts.get(section, 0) <= 0:
            counts[section] = max(have - SPARES[section], 1)
    return {k: v for k, v in counts.items() if v > 0} or None


def attempt_count(section: str, n_questions: int,
                  choices: Optional[Dict[str, Any]] = None) -> int:
    """How many of a section's `n_questions` a student attempts."""
    if n_questions <= 0:
        return 0
    if section not in CHOICE_SECTIONS:
        return n_questions
    if isinstance(choices, dict) and section in choices:
        try:
            want = int(choices[section])
        except (TypeError, ValueError):
            want = 0
        if want > 0:
            return min(want, n_questions)
    # Legacy papers (and a stored count that's unusable): one spare.
    return n_questions - 1 if n_questions > 1 else n_questions
