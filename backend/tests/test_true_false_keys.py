"""True/false keys written another way (QA 2026-12-13)."""
import json
from types import SimpleNamespace

from app.core.answer_text import true_false_value
from app.core.question_shape import clean_edited_question
from app.routers.student import _question_results
from app.services.ai_service import _parse_questions


def test_key_spellings_mark_the_app_taps():
    for key, right in [("T", "True"), ("Yes", "True"), ("सही", "True"), ("F", "False"), ("गलत", "False")]:
        t = SimpleNamespace(questions=[{"id": 1, "type": "true_false", "question": "q", "answer": key, "marks": 1}])
        wrong = "False" if right == "True" else "True"
        assert _question_results(t, {"1": right}, student_id=1, test_id=1)["1"]
        assert not _question_results(t, {"1": wrong}, student_id=1, test_id=1)["1"]


def test_editor_and_generator_store_true_or_false():
    q = {"type": "true_false", "question": "q", "answer": "yes", "marks": 1}
    assert clean_edited_question(q, 1) is None and q["answer"] == "True"
    assert clean_edited_question({"type": "true_false", "question": "q", "answer": "Maybe", "marks": 1}, 1)
    raw = json.dumps([{"type": "true_false", "question": "Sky is blue", "answer": a, "marks": 1} for a in ["T", "गलत", "Maybe"]])
    assert [q["answer"] for q in _parse_questions(raw)] == ["True", "False"]
    assert true_false_value("Perhaps") is None
