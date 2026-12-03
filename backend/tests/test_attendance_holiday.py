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
    assert src.index("is_declared_holiday(") < src.index("db.add(")
