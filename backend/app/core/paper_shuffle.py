"""Shuffling an offline paper (the question-paper skill's Rules 4 and 5).

Questions are shuffled within each section (type), and every MCQ's options
are shuffled with its answer letter moved to wherever the right option
landed. Done in code, before the paper and answer key are built from the
same stored list, so the key always matches the paper.
"""
import random
from typing import Any, Dict, List, Optional


def shuffle_mcq_options(q: Dict[str, Any], rng: random.Random) -> Dict[str, Any]:
    options = q.get("options")
    answer = str(q.get("answer") or "").strip().upper()
    if not isinstance(options, dict) or answer not in options or len(options) < 2:
        return q
    letters = sorted(options)
    texts = [options[k] for k in letters]
    right = options[answer]
    order = list(range(len(texts)))
    rng.shuffle(order)
    new_texts = [texts[i] for i in order]
    q = dict(q)
    q["options"] = {letters[i]: new_texts[i] for i in range(len(letters))}
    # The right option's new letter (first match: a duplicate text would be
    # wrong either way, and keeps its original letter's position semantics).
    q["answer"] = letters[order.index(texts.index(right))] if right in texts else answer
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
            qs = [shuffle_mcq_options(q, rng) for q in qs]
        out.extend(qs)
    for i, q in enumerate(out):
        q["id"] = i + 1
    return out
