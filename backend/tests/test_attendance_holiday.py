import inspect

import pytest

from app.core.attendance_window import is_declared_holiday


@pytest.mark.parametrize("flags, holiday", [
    ([], False),              # no timetable: not a holiday
    ([True], True),
    ([True, True], True),
    ([True, False], False),   # a period is taught
    ([False], False),
])
def test_is_declared_holiday(flags, holiday):
    assert is_declared_holiday(flags) is holiday


def test_checked_before_anything_is_saved():
    from app.routers import teacher
    src = inspect.getsource(teacher.mark_attendance)
    assert src.index("is_holiday(") < src.index("db.add(")


def test_every_attendance_figure_leaves_holidays_out():
    from app.routers import admin, parent, student
    for fn in (student.get_my_attendance, student.get_my_attendance_summary,
               student.get_class_attendance_leaderboard, student.get_student_dashboard_summary,
               parent.get_child_attendance, parent.get_child_attendance_summary,
               admin.download_attendance_report):
        assert "not_on_holiday(" in inspect.getsource(fn), fn.__name__


def test_parent_percentage_is_this_year_like_the_childs():
    from app.routers import parent
    assert "year_started_at(" in inspect.getsource(parent.get_child_attendance_summary)


def test_every_timetable_change_syncs_attendance_xp():
    from app.routers import admin, teacher
    for fn in (teacher.create_timetable_slot, teacher.delete_timetable_for_grade_date):
        assert "sync_attendance_xp(" in inspect.getsource(fn)
    assert "sync_lifted(" in inspect.getsource(admin.clear_all_timetable_slots)
