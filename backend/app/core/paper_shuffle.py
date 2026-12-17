"""Shuffling an offline paper (the question-paper skill's Rules 4 and 5).

Questions are shuffled within each section (type), and every MCQ's options
are shuffled with its answer letter moved to wherever the right option
landed. Done in code, before the paper and answer key are built from the
same stored list, so the key always matches the paper.
"""
import random
from typing import Any, Dict, List, Optional


def shuffle_mcq_options(q: Dict[str, Any], rng: random.Random,
                        target: Optional[int] = None) -> Dict[str, Any]:
    """Shuffle the options; with `target`, the right one lands at that
    position (so a paper's answers can be spread over a, b, c, d)."""
    options = q.get("options")
    answer = str(q.get("answer") or "").strip().upper()
    if not isinstance(options, dict) or answer not in options or len(options) < 2:
        return q
    letters = sorted(options)
    right_i = letters.index(answer)
    wrong = [i for i in range(len(letters)) if i != right_i]
    rng.shuffle(wrong)
    pos = target % len(letters) if target is not None else rng.randrange(len(letters))
    order = wrong[:pos] + [right_i] + wrong[pos:]
    q = dict(q)
    q["options"] = {letters[i]: options[letters[j]] for i, j in enumerate(order)}
    q["answer"] = letters[pos]
    return q


def shuffle_paper(questions: List[Dict[str, Any]],
                  rng: Optional[random.Random] = None) -> List[Dict[str, Any]]:
    """Questions shuffled within their type, MCQ options shuffled; types stay
    in first-appearance order and ids are renumbered 1..n."""
    rng = rng or random.SystemRandom()
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for q in questions or []:
        groups.setdefault(str(q.get("type", "")).lower(), []).append(q)
    out: List[Dict[str, Any]] = []
    for q_type, qs in groups.items():
        qs = list(qs)
        rng.shuffle(qs)
        if q_type == "mcq":
            # Spread the right answers evenly over the letters (pure chance
            # put 3 of 4 on "d" in the first real paper, 2026-12-17).
            n = max((len(q.get("options") or {}) for q in qs), default=4) or 4
            slots = [i % n for i in range(len(qs))]
            rng.shuffle(slots)
            qs = [shuffle_mcq_options(q, rng, slots[i]) for i, q in enumerate(qs)]
        out.extend(qs)
    for i, q in enumerate(out):
        q["id"] = i + 1
    return out
