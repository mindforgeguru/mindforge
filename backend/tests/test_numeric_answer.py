"""Numerical answers are marked by their number (found 2026-12-09: a wrong
number with the right unit, or the unit alone, got full marks; the right
answer without a space got 0)."""
import pytest

from app.core.numeric_answer import numeric_answer_is_correct as ok


@pytest.mark.parametrize("student,key", [
    ("20 m/s", "20 m/s"), ("20m/s", "20 m/s"), ("20", "20 m/s"),
    ("9.81", "9.8 m/s²"), ("0.33 A", "0.333 A"), ("1200 J", "1,200 J"),
    ("-4 C", "-4 °C"), ("20.0 m/s", "20 m/s"),
])
def test_right_number_scores(student, key):
    assert ok(student, key) is True


@pytest.mark.parametrize("student,key", [
    ("21 m/s", "20 m/s"), ("m/s", "20 m/s"), ("50 N", "5 N"), ("", "5 N"),
    ("6 5 N", "5 N"), ("99.4 cm", "100 cm"), ("4 C", "-4 °C"),
])
def test_wrong_number_does_not(student, key):
    assert ok(student, key) is False


def test_key_without_a_number_falls_back():
    assert ok("anything", "Zero") is None


def test_grader_uses_it():
    from types import SimpleNamespace
    from app.routers.student import _grade_submission
    t = SimpleNamespace(questions=[{"id": 1, "type": "numerical",
                                    "answer": "20 m/s", "marks": 2}])
    assert _grade_submission(t, {"1": "21 m/s"}, student_id=1, test_id=1) == 0
    assert _grade_submission(t, {"1": "20m/s"}, student_id=1, test_id=1) == 2
