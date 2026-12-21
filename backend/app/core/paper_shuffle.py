"""Shuffling an offline paper (the question-paper skill's Rules 4 and 5).

Questions are shuffled within each section (type), and every MCQ's options
are shuffled with its answer letter moved to wherever the right option
landed. Done in code, before the paper and answer key are built from the
same stored list, so the key always matches the paper.
"""
import random
import re
from typing import Any, Dict, List, Optional, Tuple

# "All of the above", "none of these": only makes sense after the others. A
# real paper printed "a) all above are true" first (QA 2026-12-18).
_LAST_TAIL = r"|उपरोक्त|उपर्युक्त|इनमें से|वरील|यापैकी"
_LAST = re.compile(
    r"^\W*([a-d]\W+)?(all|none|any|both|neither)\b.*\b(above|these|those|them)\b|^\W*none\W*$"
    + _LAST_TAIL, re.IGNORECASE)
# Rule 2, frozen: online attempts saved under it must rebuild the same order.
_LAST_V2 = re.compile(
    r"^\W*([a-d]\W+)?(all|none|any|both|neither)\b.*\b(above|these|those)\b|^\W*none\W*$"
    + _LAST_TAIL, re.IGNORECASE)
# "Both (a) and (c)": names other options by letter, so nothing may move.
_LETTERS = re.compile(
    r"(?<!\w)\(?[a-d]\)?\s*(,|and|or|nor|&)\s*\(?[a-d]\)?(?!\w)", re.IGNORECASE)


# Assertion–Reason options ("Both A and R are true…") come in one standard
# order that students learn; shuffled, a paper read out of order (QA 2026-12-21).
_ASSERTION = re.compile(r"(?<!\w)A(?!\w).*(?<!\w)R(?!\w)|(?<!\w)R(?!\w).*(?<!\w)A(?!\w)")


def split_options(options: Dict[str, Any], rule: int = 3) -> Tuple[List[str], List[str]]:
    """(keys that may be shuffled, keys that must stay last in order).

    `rule` is the version stored on an online question (ORDER_RULE). Each
    student's order is rebuilt from it when marking, so an older version must
    keep giving the order its attempts were shown. 3 (2026-12-21) also keeps
    Assertion–Reason options in order and "both/neither of them" last."""
    keys = list(options)
    if rule < 3:
        if any(_LETTERS.search(str(options[k])) for k in keys):
            return [], keys
        last = [k for k in keys if _LAST_V2.search(str(options[k]))]
        return [k for k in keys if k not in last], last
    if any(_LETTERS.search(str(options[k])) or _ASSERTION.search(str(options[k]))
           for k in keys):
        return [], keys
    last = [k for k in keys if _LAST.search(str(options[k]))]
    return [k for k in keys if k not in last], last


# Online tests shuffle per student when shown, and store the letter tapped.
# Only questions marked with this use `split_options`: changing the order of a
# test already answered would mark its saved letters against other options.
ORDER_RULE = "option_order"


def mark_option_order(questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    for q in questions or []:
        if str(q.get("type", "")).lower() == "mcq":
            q[ORDER_RULE] = 3  # see split_options
    return questions


def shuffle_mcq_options(q: Dict[str, Any], rng: random.Random,
                        target: Optional[int] = None) -> Dict[str, Any]:
    """Shuffle the options; with `target`, the right one lands at that
    position (so a paper's answers can be spread over a, b, c, d). Options
    such as "all of the above" stay last."""
    options = q.get("options")
    answer = str(q.get("answer") or "").strip().upper()
    if not isinstance(options, dict) or answer not in options or len(options) < 2:
        return q
    letters = sorted(options)
    moving, last = split_options({x: options[x] for x in letters})
    order = [x for x in moving if x != answer]
    rng.shuffle(order)
    if answer in moving:
        free = len(moving)
        order.insert(target % free if target is not None else rng.randrange(free),
                     answer)
    order += last
    q = dict(q)
    q["options"] = {letters[i]: options[k] for i, k in enumerate(order)}
    q["answer"] = letters[order.index(answer)]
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
