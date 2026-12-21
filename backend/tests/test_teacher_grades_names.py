"""The teacher's marks list names each student (QA 2026-12-21).

With "All Grades" chosen the app loads no roster, so every card was an
anonymous score. The route now sends the student's username with each mark.
"""
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.routers import teacher


def _grade(i, student):
    return SimpleNamespace(
        id=i, student_id=student, teacher_id=5, subject="Mathematics",
        chapter="Test: chapter 3", test_id=None, marks_obtained=40.0,
        max_marks=80.0, percentage=50.0, grade_type="offline",
        created_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
        class_high=None, class_low=None, missed=False)


def test_each_mark_carries_the_student_name():
    result = MagicMock()
    result.all.return_value = [(_grade(1, 11), "kabir_singh"),
                               (_grade(2, 12), None)]  # a removed account
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    q = MagicMock()
    for step in ("where", "join", "add_columns", "outerjoin", "order_by",
                 "offset", "limit"):
        getattr(q, step).return_value = q
    me = SimpleNamespace(id=5, school_id=1)
    with patch.object(teacher, "select", return_value=q):
        out = asyncio.run(teacher.get_grades(
            grade=None, subject=None, student_id=None, skip=0, limit=50,
            db=db, current_teacher=me))
    assert [g.student_username for g in out] == ["kabir_singh", None]
    assert out[0].marks_obtained == 40.0
    q.add_columns.assert_called_once()
    q.outerjoin.assert_called_once()  # a removed student keeps the mark
