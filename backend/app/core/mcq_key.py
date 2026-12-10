"""Reading an MCQ answer key the way a teacher would.

The AI is asked for the answer letter, but keys like "B) Mitochondria",
"Option C" and "(b)" were stored as they came. They matched neither an option
letter nor an option's text, so every student who chose the right option
scored 0, and the review showed no correct option. Options sent as a list
instead of an A-D map were dropped, leaving an MCQ with nothing to tap (found
2026-12-09).

`resolve_mcq_key` maps a key to the option it names; the generator stores
that letter, and the grader and review use it so tests saved before still
mark correctly.
"""
import re
from typing import Any, Dict, Optional

from app.core.answer_text import normalize_answer

_LEADING_LETTER = re.compile(
    r"^[\(\[]?\s*(?:option|ans(?:wer)?)?\s*[:\-]?\s*[\(\[]?\s*([a-z])\s*[\)\]\.:\-]?(?:\s+(.*))?$"
)


def options_as_dict(raw: Any) -> Optional[Dict[str, str]]:
    """Options as {"A": text, ...}; a list becomes A, B, C... in order, and
    lower-case letter keys become capitals (the PDF prints only A-D, so a
    paper keyed a-d printed questions with no options)."""
    if isinstance(raw, dict) and raw:
        keys = [str(k).strip() for k in raw]
        if (all(len(k) == 1 and k.isalpha() for k in keys)
                and len({k.upper() for k in keys}) == len(keys)):
            keys = [k.upper() for k in keys]
        return {k: str(v) for k, v in zip(keys, raw.values())}
    if isinstance(raw, list) and raw:
        return {chr(65 + i): str(v) for i, v in enumerate(raw[:26])}
    return None


def resolve_mcq_key(options: Dict[str, Any], answer: Any) -> Optional[str]:
    """The option key `answer` names, or None if it names none (or two)."""
    if not isinstance(options, dict) or not options:
        return None
    ans = str(answer or "").strip().lower()
    if not ans:
        return None
    for k in options:
        if str(k).strip().lower() == ans:
            return k
    norm = normalize_answer(ans)
    by_text = [k for k, v in options.items() if normalize_answer(str(v)) == norm and norm]
    if len(by_text) == 1:
        return by_text[0]
    m = _LEADING_LETTER.match(ans)
    if m:
        letter, rest = m.group(1), (m.group(2) or "").strip()
        keyed = [k for k in options if str(k).strip().lower() == letter]
        if len(keyed) == 1:
            k = keyed[0]
            # "B) Mitochondria" must name B's own text, not another option's.
            if not rest or normalize_answer(rest) == normalize_answer(str(options[k])):
                return k
    return None


def clean_edited_mcq(q: Dict[str, Any], number: int) -> Optional[str]:
    """Tidy an MCQ from the teacher's editor in place, or say what's wrong.

    The editor always sends A-D and a free-text answer, so a cleared option
    became a blank choice students could tap, and a typo like "E" was saved
    as the key, scoring every student 0 (found 2026-12-10). Blank options are
    dropped, at least two must remain, and the answer is stored as the
    letter of the option it names."""
    options = options_as_dict(q.get("options"))
    options = {k: v for k, v in (options or {}).items() if str(v).strip()}
    if len(options) < 2:
        return f"Question {number}: an MCQ needs at least two options."
    key = resolve_mcq_key(options, q.get("answer"))
    if key is None:
        return (f"Question {number}: the correct answer must be one of its "
                f"options ({', '.join(options)}).")
    q["options"] = options
    q["answer"] = key
    return None
