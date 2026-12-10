"""A revoked or deactivated teacher's name stays off students' and parents'
timetables from today on, but stays on past days."""
import inspect
from datetime import date

from sqlalchemy import Boolean, Column, Date, DateTime, Integer, MetaData, String, Table, select
from sqlalchemy.dialects import postgresql

from app.core.slot_teacher import slot_teacher_join

# conftest stubs the declarative Base, so the models aren't mapped here; plain
# tables with the same column names stand in for them.
_md = MetaData()
_slots = Table("timetable_slots", _md, Column("id", Integer), Column("teacher_id", Integer),
               Column("slot_date", Date))
_users = Table("users", _md, Column("id", Integer), Column("username", String),
               Column("is_active", Boolean), Column("is_approved", Boolean),
               Column("deleted_at", DateTime))


def _sql(today):
    teacher = _users.alias("teacher")
    stmt = select(_slots.c.id, teacher.c.username).outerjoin(
        teacher, slot_teacher_join(_slots.c, teacher.c, today))
    return str(stmt.compile(dialect=postgresql.dialect(),
                            compile_kwargs={"literal_binds": True}))


def test_join_requires_a_teaching_teacher_unless_the_day_is_past():
    sql = _sql(date(2026, 12, 1))
    on = sql.split(" ON ", 1)[1]
    assert "timetable_slots.teacher_id = teacher.id" in on
    assert "timetable_slots.slot_date < '2026-12-01'" in on
    assert "teacher.is_active IS true" in on
    assert "teacher.is_approved IS true" in on
    assert "teacher.deleted_at IS NULL" in on
    # An outer join: the period itself is never dropped.
    assert "LEFT OUTER JOIN" in sql


def test_student_and_parent_timetables_use_it():
    from app.routers import parent, student
    for fn in (student.get_my_timetable, student.get_student_dashboard_summary,
               parent.get_child_timetable, parent.get_parent_dashboard_summary):
        src = inspect.getsource(fn)
        assert "slot_teacher_join(" in src, fn.__name__
        assert "TimetableSlot.teacher_id == Teacher" not in src, fn.__name__


def test_teacher_full_timetable_names_the_teacher():
    """The teacher's Full Timetable showed a blank line where each period's
    teacher goes: GET /teacher/timetable sent only teacher_id (2026-12-10)."""
    from app.routers import teacher
    from app.schemas.timetable import TimetableSlotResponse
    assert "teacher_username" in TimetableSlotResponse.model_fields
    src = inspect.getsource(teacher.get_timetable)
    assert "slot_teacher_join(" in src
    assert "teacher_username" in src
