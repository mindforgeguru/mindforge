"""MCQ answer keys are read as the option they name (found 2026-12-09: keys
like "B) Mitochondria" or "Option C" matched no option, so students who chose
right scored 0; list-shaped options were dropped)."""
import json
from types import SimpleNamespace

import pytest

from app.core.mcq_key import options_as_dict, resolve_mcq_key

OPTS = {"A": "Nucleus", "B": "Mitochondria", "C": "Ribosome", "D": "Golgi"}


@pytest.mark.parametrize("answer,key", [
    ("B", "B"), ("b", "B"), ("Mitochondria", "B"), ("mitochondria.", "B"),
    ("B) Mitochondria", "B"), ("(b)", "B"), ("Option C", "C"), ("C.", "C"),
    ("Answer: D", "D"), ("d - golgi", "D"),
])
def test_keys_resolve(answer, key):
    assert resolve_mcq_key(OPTS, answer) == key


@pytest.mark.parametrize("answer", ["E", "", "B) Nucleus", "Lysosome", None])
def test_unresolvable_or_contradictory(answer):
    assert resolve_mcq_key(OPTS, answer) is None


def test_list_options_become_letters():
    assert options_as_dict(["x", "y"]) == {"A": "x", "B": "y"}
    assert options_as_dict(None) is None


def test_generator_stores_the_letter_and_drops_unmarkable():
    from app.services.ai_service import _parse_questions
    raw = json.dumps([
        {"type": "mcq", "question": "Q1", "options": OPTS, "answer": "B) Mitochondria"},
        {"type": "mcq", "question": "Q2", "options": list(OPTS.values()), "answer": "C"},
        {"type": "mcq", "question": "Q3", "options": OPTS, "answer": "E"},
    ])
    out = _parse_questions(raw)
    assert [(q["question"], q["answer"]) for q in out] == [("Q1", "B"), ("Q2", "C")]
    assert out[1]["options"]["C"] == "Ribosome"


def test_grader_reads_an_old_style_key():
    from app.routers.student import _grade_submission, _mcq_display_order
    order = _mcq_display_order(1, list(OPTS), student_id=5, test_id=9)
    right, wrong = chr(65 + order.index("B")), chr(65 + order.index("A"))
    t = SimpleNamespace(questions=[{"id": 1, "type": "mcq", "options": OPTS,
                                    "answer": "B) Mitochondria", "marks": 1}])
    assert _grade_submission(t, {"1": right}, student_id=5, test_id=9) == 1
    assert _grade_submission(t, {"1": wrong}, student_id=5, test_id=9) == 0


def test_review_marks_the_right_option():
    from app.routers.student import _personalize_questions_for_review, _mcq_display_order
    q = [{"id": 1, "type": "mcq", "options": OPTS, "answer": "Option B"}]
    out = _personalize_questions_for_review(q, student_id=5, test_id=9)[0]
    assert out["options"][out["answer"]] == "Mitochondria"


def test_generator_capitalises_letter_keys():
    from app.services.ai_service import _parse_questions
    raw = json.dumps([{"type": "mcq", "question": "Q", "answer": "(b)",
                       "options": {"a": "x", "b": "y", "c": "z", "d": "w"}}])
    q = _parse_questions(raw)[0]
    assert q["options"] == {"A": "x", "B": "y", "C": "z", "D": "w"} and q["answer"] == "B"
