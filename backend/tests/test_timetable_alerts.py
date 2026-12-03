import inspect
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.core.school_time import school_today
from app.core.timetable_alerts import timetable_alert
from app.schemas.timetable import TimetableSlotCreate

T = date(2026, 12, 2)


def test_holiday_is_announced_as_a_holiday():
    title, body = timetable_alert(8, T, T, True, " Diwali ")
    assert (title, body) == ("Holiday", "2026-12-02 is a holiday for Grade 8: Diwali")
    assert timetable_alert(8, T, T, True, None)[1].endswith("Grade 8.")


def test_past_days_are_not_announced():
    assert timetable_alert(8, T - timedelta(days=1), T, False) is None
    assert timetable_alert(8, T - timedelta(days=1), T, True) is None


def test_normal_day():
    assert timetable_alert(8, T, T, False)[0] == "Timetable Ready"


@pytest.mark.parametrize("days, ok", [(0, True), (-300, True), (300, True), (400, False), (-400, False)])
def test_slot_date_window(days, ok):
    kw = dict(grade=8, slot_date=school_today() + timedelta(days=days), period_number=1)
    if ok:
        TimetableSlotCreate(**kw)
    else:
        with pytest.raises(ValidationError):
            TimetableSlotCreate(**kw)


def test_parents_get_their_own_screen_and_clearing_is_announced():
    from app.routers import admin, teacher
    assert '"/parent/timetable"' in inspect.getsource(teacher.create_timetable_slot)
    assert "timetable_updated" in inspect.getsource(admin.clear_all_timetable_slots)


def test_teaching_a_period_ends_the_holiday():
    from app.routers import teacher
    src = inspect.getsource(teacher.create_timetable_slot)
    assert src.index("if not payload.is_holiday:") < src.index("is_holiday == True")
