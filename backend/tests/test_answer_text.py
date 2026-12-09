"""Typed answers are compared without punctuation, case or spacing (found
2026-12-09: "photosynthesis." scored 0 against "Photosynthesis")."""
from types import SimpleNamespace

import pytest

from app.core.answer_text import normalize_answer


def _score(q_type, key, answer):
    from app.routers.student import _grade_submission
    t = SimpleNamespace(questions=[{"id": 1, "type": q_type, "answer": key, "marks": 1}])
    return _grade_submission(t, {"1": answer}, student_id=1, test_id=1)


@pytest.mark.parametrize("q_type,key,answer", [
    ("fill_blank", "Photosynthesis", "photosynthesis."),
    ("fill_blank", "photosynthesis.", "Photosynthesis"),
    ("fill_blank", "carbon dioxide", "carbon  dioxide"),
    ("fill_blank", "Carbon-dioxide", "carbon dioxide"),
    ("fill_blank", "Newton's", "newtons"),
    ("fill_blank", "प्रकाश संश्लेषण", "प्रकाश संश्लेषण।"),
    ("vsa", "Mitochondria.", "mitochondria"),
    ("vsa", "The mitochondria", "Mitochondria!"),
    ("true_false", "True.", "True"),
])
def test_same_answer_scores(q_type, key, answer):
    assert _score(q_type, key, answer) == 1


@pytest.mark.parametrize("q_type,key,answer", [
    ("fill_blank", "nucleus", "mitochondria"),
    ("fill_blank", "right", "."),
    ("fill_blank", "!", "?"),
    ("vsa", "Joule", ""),
    ("true_false", "True", "False"),
])
def test_different_answer_does_not(q_type, key, answer):
    assert _score(q_type, key, answer) == 0


def test_indic_vowel_signs_are_kept():
    # Dropping combining marks would make different Hindi words equal.
    assert normalize_answer("कमल") != normalize_answer("कमला")
    assert normalize_answer("किताब") == "किताब"
