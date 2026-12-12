"""A blank's key may list accepted answers (QA 2026-12-13)."""
from types import SimpleNamespace

from app.routers.student import _question_results


def _right(key, answer):
    t = SimpleNamespace(questions=[{"id": 1, "type": "fill_blank", "question": "q", "answer": key, "marks": 1}])
    return _question_results(t, {"1": answer}, student_id=1, test_id=1)["1"]


def test_listed_alternatives_each_count():
    assert _right("Delhi / New Delhi", "Delhi") and _right("Delhi/New Delhi", "New Delhi")
    assert _right("mitochondria or mitochondrion", "mitochondrion")
    assert not _right("Delhi / New Delhi", "Mumbai")


def test_fractions_and_plain_words_are_one_answer():
    assert not _right("1/2", "1") and _right("1/2", "1/2")
    assert not _right("Either or", "either")
