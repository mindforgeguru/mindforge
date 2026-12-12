"""An MCQ stored as "MCQ" is shuffled and marked the same way (QA 2026-12-13).

Older generated tests kept the model's spelling of the type. The attempt
shuffled options only for exactly "mcq" while marking lower-cased it, so most
students who tapped the right answer scored 0."""
from types import SimpleNamespace

from app.routers.student import (
    _personalize_questions, _personalize_questions_for_review, _question_results,
)

OPTS = {"A": "Paris", "B": "Delhi", "C": "Rome", "D": "Oslo"}


def test_uppercase_mcq_right_answer_is_marked_right_for_every_student():
    for typ in ("mcq", "MCQ"):
        for sid in range(1, 60):
            t = SimpleNamespace(questions=[{"id": 1, "type": typ, "question": "Capital?",
                                            "options": dict(OPTS), "answer": "B", "marks": 1}])
            shown = _personalize_questions(t.questions, student_id=sid, test_id=9)[0]["options"]
            tap = next(k for k, v in shown.items() if v == "Delhi")
            assert _question_results(t, {"1": tap}, student_id=sid, test_id=9)["1"], (typ, sid)
            rv = _personalize_questions_for_review(t.questions, student_id=sid, test_id=9)[0]
            assert rv["options"][rv["answer"]] == "Delhi"
