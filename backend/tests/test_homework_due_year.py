"""Homework due dates stop a year ahead, like the app's picker (QA 2026-12-12):
a typed year made every late completion count as on time for XP."""

import inspect

from app.routers import teacher


def test_create_homework_caps_due_date_at_a_year():
    src = inspect.getsource(teacher.create_homework)
    assert "today + timedelta(days=365)" in src
    assert "Pick a due date within a year of today." in src
