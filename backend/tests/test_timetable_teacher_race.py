"""One teacher can't be booked into two grades for the same period by saves
sent at once.

The clash check read the timetable and then wrote; two saves (grade 8 and
grade 9, same teacher, date and period) both read before either wrote, and
both were stored. The check now holds a transaction lock keyed on the
teacher, date and period first.
"""
import inspect


def test_clash_check_runs_under_a_lock_for_that_teacher_period():
    from app.routers import teacher   # lazily: see test_fee_payment_race
    src = inspect.getsource(teacher.create_timetable_slot)
    lock = src.index("pg_advisory_xact_lock")
    assert lock < src.index("clash_grade = ")
    key = src[lock:src.index("clash_grade = ")]
    for part in ("payload.teacher_id", "payload.slot_date", "payload.period_number"):
        assert part in key
