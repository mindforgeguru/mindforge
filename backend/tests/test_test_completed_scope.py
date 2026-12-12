"""test_completed reaches the test's grade and staff, not the whole school
(QA 2026-12-12: every marks save woke every phone in every grade)."""

import inspect

from app.routers import student, teacher


def _block(src, start):
    i = src.index(start)
    return src[i - 400:i + 200]


def test_teacher_marks_save_scopes_to_the_grade():
    src = inspect.getsource(teacher.save_offline_grades)
    block = _block(src, '"event": "test_completed"')
    assert "publish_to_grade(" in block and "include_staff=True" in block
    assert "publish_to_school(" not in block


def test_class_finished_event_scopes_to_the_grade():
    src = inspect.getsource(student)
    block = _block(src, '"event": "test_completed"')
    assert "publish_to_grade(" in block and "include_staff=True" in block
