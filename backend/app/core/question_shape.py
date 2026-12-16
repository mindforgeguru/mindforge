"""The shape of a question saved from the teacher's editor (QA 2026-12-13).

Generated questions are normalised in ai_service (plain strings, options as a
letter map); edited ones were saved as sent. A question whose text was a
number, whose type was an object, or whose options were a list made every
student's test screen fail to open (the app reads these fields as String and
Map), and nothing bounded their size (200 questions of 40 KB saved).
"""
from typing import Any, Dict, Optional

from app.core.answer_text import true_false_value
from app.core.text_clean import clean_text

QUESTION_TYPES = {"mcq", "true_false", "fill_blank", "match_following", "vsa",
                  "short_answer", "long_answer", "diagram", "numerical"}
# Written answers a teacher marks by hand: offline tests only.
OFFLINE_ONLY_TYPES = {"match_following": "Match the following", "short_answer": "Short answer",
                      "long_answer": "Long answer", "diagram": "Diagram"}
_FIELDS = {"id", "type", "question", "options", "answer", "marks",
           "source_category", "column_a", "column_b"}
QUESTION_MAX = 5000
ANSWER_MAX = 5000
OPTION_MAX = 1000
MAX_OPTIONS = 10
COLUMN_MAX_ITEMS = 20


def _text(v: Any) -> Optional[str]:
    """Plain text from a string or a number; None for anything else."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        v = str(v)
    if not isinstance(v, str):
        return None
    return clean_text(v).strip()


def clean_edited_question(q: Dict[str, Any], number: int) -> Optional[str]:
    """Normalise one edited question in place, or say what's wrong."""
    where = f"Question {number}"
    q_type = q.get("type", "vsa")
    if not isinstance(q_type, str) or q_type.strip().lower() not in QUESTION_TYPES:
        return f"{where}: choose a question type."
    q["type"] = q_type.strip().lower()

    text = _text(q.get("question"))
    if not text:
        return f"{where}: the question can't be empty."
    if len(text) > QUESTION_MAX:
        return f"{where}: the question must be at most {QUESTION_MAX} characters."
    q["question"] = text

    raw_answer = q.get("answer")
    if isinstance(raw_answer, bool):
        # A true/false key stored the way the generator writes it.
        raw_answer = "True" if raw_answer else "False"
    answer = "" if raw_answer is None else _text(raw_answer)
    if answer is None:
        return f"{where}: the answer must be text."
    if len(answer) > ANSWER_MAX:
        return f"{where}: the answer must be at most {ANSWER_MAX} characters."
    q["answer"] = answer
    if q["type"] == "true_false" and answer:
        tf = true_false_value(answer)
        if tf is None:
            return f"{where}: a true/false answer must be True or False."
        q["answer"] = "True" if tf else "False"

    options = q.get("options")
    if options is not None:
        if isinstance(options, list):
            # The MCQ check maps a list onto A, B, C...; other types have none.
            if q["type"] != "mcq":
                options = None
        elif not isinstance(options, dict):
            return f"{where}: the options must be a list of choices."
        if isinstance(options, dict):
            if len(options) > MAX_OPTIONS:
                return f"{where}: at most {MAX_OPTIONS} options."
            cleaned = {}
            for k, v in options.items():
                tv = _text(v)
                if tv is None:
                    return f"{where}: each option must be text."
                if len(tv) > OPTION_MAX:
                    return f"{where}: each option must be at most {OPTION_MAX} characters."
                cleaned[str(k)[:5]] = tv
            options = cleaned
        elif isinstance(options, list):
            if len(options) > MAX_OPTIONS:
                return f"{where}: at most {MAX_OPTIONS} options."
            if any(_text(v) is None for v in options):
                return f"{where}: each option must be text."
            options = [_text(v) for v in options]
            if any(len(v) > OPTION_MAX for v in options):
                return f"{where}: each option must be at most {OPTION_MAX} characters."
    q["options"] = options

    for col in ("column_a", "column_b"):
        if col in q:
            items = q[col]
            if items is None:
                continue
            if not isinstance(items, list) or len(items) > COLUMN_MAX_ITEMS:
                return f"{where}: match the following takes up to {COLUMN_MAX_ITEMS} items per column."
            texts = [_text(x) for x in items]
            if any(t is None or len(t) > OPTION_MAX for t in texts):
                return f"{where}: each matching item must be text, at most {OPTION_MAX} characters."
            q[col] = texts

    if q["type"] == "match_following" and (
            len(q.get("column_a") or []) < 2 or len(q.get("column_b") or []) < 2):
        # Without its columns the paper printed an empty table (2026-12-16).
        return f"{where}: match the following needs at least two items in each column."

    src = q.get("source_category")
    if src is not None and not isinstance(src, (str, int)):
        q["source_category"] = None

    for key in list(q):
        if key not in _FIELDS:
            del q[key]
    return None
