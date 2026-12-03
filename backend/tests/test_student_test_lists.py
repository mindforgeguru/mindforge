"""Student and parent test lists carry a question count, not the paper."""
from datetime import datetime, timezone
from types import SimpleNamespace

from app.models.test import TestType
from app.routers.student import _tests_without_answers


def test_lists_hide_questions_answers_and_files():
    t = SimpleNamespace(
        id=1, title="T", teacher_id=2, grade=8, subject="Physics",
        source_file_url="mindforge-tests/paper.pdf", answer_key_url="mindforge-tests/key.pdf",
        test_type=TestType.online, total_marks=2.0, time_limit_minutes=5,
        questions=[{"id": 1, "question": "q", "options": {"A": "1"}, "answer": "A"}, {"id": 2}],
        is_published=True, created_at=datetime.now(timezone.utc), expires_at=None,
        is_graded=False, auto_generated=False, generation_status="ready",
        generation_error=None, can_manage=True)
    [r] = _tests_without_answers([t])
    assert r.questions == [{"id": 1}, {"id": 2}]
    assert r.source_file_url is None and r.answer_key_url is None
    assert len(t.questions[0]) == 4  # the stored test is untouched
