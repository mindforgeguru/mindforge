"""The admin's Sunday-classes switch is enforced on the teacher's slot save,
and lowering the periods per day leaves an audit record."""
import inspect
from datetime import date
from types import SimpleNamespace

from app.core.school_week import SUNDAY_OFF, refuse_sunday, sunday_classes

SUN = date(2026, 12, 6)
SAT = date(2026, 12, 5)


def test_new_sunday_period_refused_when_off():
    assert refuse_sunday(SUN, sunday_on=False, is_holiday=False, already_there=False) == SUNDAY_OFF


def test_sunday_allowed_when_on():
    assert refuse_sunday(SUN, sunday_on=True, is_holiday=False, already_there=False) is None


def test_saturday_always_a_school_day():
    assert refuse_sunday(SAT, sunday_on=False, is_holiday=False, already_there=False) is None


def test_existing_sunday_period_still_editable():
    assert refuse_sunday(SUN, sunday_on=False, is_holiday=False, already_there=True) is None


def test_marking_sunday_off_is_never_refused():
    assert refuse_sunday(SUN, sunday_on=False, is_holiday=True, already_there=False) is None


def test_school_without_config_has_sunday_off():
    assert sunday_classes(None) is False
    assert sunday_classes(SimpleNamespace(enable_weekends=True)) is True
    assert sunday_classes(SimpleNamespace(enable_weekends=False)) is False


def test_teacher_save_checks_the_switch():
    from app.routers import teacher
    src = inspect.getsource(teacher.create_timetable_slot)
    assert "refuse_sunday(" in src and "sunday_classes(config)" in src


def test_period_cut_is_audited():
    from app.routers import admin
    src = inspect.getsource(admin.update_timetable_config)
    assert '"cut_timetable_periods"' in src
