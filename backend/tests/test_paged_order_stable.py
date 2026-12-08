"""Paged lists need a total order, or pages repeat and skip rows.

The app now walks every page of a student's grades and attendance. Marks
saved together share created_at and a day's periods share a date, so
ordering by those alone let Postgres return the same row on two pages and
drop another. Each paged query breaks ties on id (and period).
"""
import inspect


def _src(mod, fn):
    import importlib
    return inspect.getsource(getattr(importlib.import_module(mod), fn))


def test_student_grades_break_ties_on_id():
    assert "Grade.id.desc()" in _src("app.routers.student", "get_my_grades")


def test_parent_lists_break_ties():
    assert "Grade.id.desc()" in _src("app.routers.parent", "get_child_grades")
    src = _src("app.routers.parent", "get_child_attendance")
    assert "Attendance.period, Attendance.id" in src
