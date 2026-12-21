"""A teacher can open one student's answers on an online test (2026-12-21).

The test's Grades tab showed only scores, so a right answer marked wrong
("Ganges" for Ganga) went unnoticed. The new route serves what the student's
own review shows, key included.
"""
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.paper_shuffle import mark_option_order
from app.routers import student, teacher

QUESTIONS = mark_option_order([
    {"id": 1, "type": "mcq", "marks": 1, "question": "Gas for photosynthesis?",
     "options": {"A": "Oxygen", "B": "Carbon dioxide", "C": "Nitrogen", "D": "Hydrogen"},
     "answer": "B"},
    {"id": 2, "type": "vsa", "marks": 1, "question": "Longest river in India?",
     "options": None, "answer": "Ganga"},
    {"id": 3, "type": "true_false", "marks": 1, "question": "The Sun is a star.",
     "options": None, "answer": "True"},
])


def _call(row):
    result = MagicMock()
    result.first.return_value = row
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    q = MagicMock()
    for step in ("join", "where"):
        getattr(q, step).return_value = q
    with patch.object(teacher, "select", return_value=q):
        return asyncio.run(teacher.get_submission_answers(
            test_id=806, submission_id=852, db=db,
            current_teacher=SimpleNamespace(id=5, school_id=1)))


def _row(finalized=True, answers=None):
    t = SimpleNamespace(id=806, title="GK check", subject="Social Science",
                        total_marks=3.0, questions=QUESTIONS,
                        expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc))
    s = SimpleNamespace(id=852, student_id=24799, score=1.0, answers=answers or {},
                        is_finalized=finalized, auto_submitted=False,
                        started_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
                        attempt_expires_at=datetime(2026, 12, 21, 1, tzinfo=timezone.utc))
    return (s, t, SimpleNamespace(username="kabir_singh"))


def test_another_school_or_wrong_test_is_not_found():
    with pytest.raises(HTTPException) as e:
        _call(None)
    assert e.value.status_code == 404


def test_not_while_the_student_is_still_answering():
    with pytest.raises(HTTPException) as e:
        _call(_row(finalized=False))
    assert e.value.status_code == 409


def test_shows_what_the_student_saw_with_the_key_and_verdicts():
    # The letter the student tapped for "Carbon dioxide" in their own order.
    shown = student._personalize_questions_for_review(
        QUESTIONS, student_id=24799, test_id=806)
    co2 = next(k for k, v in shown[0]["options"].items() if v == "Carbon dioxide")
    out = _call(_row(answers={"1": co2, "2": "The Ganges", "3": "True"}))
    assert out["student_name"] == "kabir_singh"
    assert out["questions"][0]["options"] == shown[0]["options"]
    assert out["questions"][0]["answer"] == co2          # key, in their letters
    assert out["questions"][1]["answer"] == "Ganga"      # never withheld
    assert out["answers_available_at"] is None
    assert out["correct"] == {"1": True, "2": False, "3": True}
    assert out["student_answers"]["2"] == "The Ganges"
