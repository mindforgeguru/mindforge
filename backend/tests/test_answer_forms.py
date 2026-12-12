"""Correct answers typed another way still match (QA 2026-12-13)."""

from types import SimpleNamespace

from app.core.answer_text import normalize_answer as n
from app.routers.student import _grade_submission, _question_results


def test_invisible_characters_and_unicode_forms_match():
    for key, typed in [("mitochondria", "mito​chondria"), ("क्ष", "क्‍ष"),
                       ("कक्षा", "कक्‌षा"), ("café", "café"), ("2", "２"),
                       ("x2", "x²"), ("H2O", "H₂O")]:
        assert n(key) == n(typed), (key, typed)


def test_different_answers_still_differ():
    assert n("Delhi") != n("Mumbai")
    assert n("कक्षा") != n("कक्ष")


def test_results_and_score_agree():
    test = SimpleNamespace(questions=[
        {"id": 1, "type": "fill_blank", "answer": "Mitochondria", "marks": 2},
        {"id": 2, "type": "fill_blank", "answer": "Delhi", "marks": 1},
    ])
    answers = {"1": "mito​chondria", "2": "Mumbai"}
    assert _question_results(test, answers, student_id=1, test_id=1) == {"1": True, "2": False}
    assert _grade_submission(test, answers, student_id=1, test_id=1) == 2.0
