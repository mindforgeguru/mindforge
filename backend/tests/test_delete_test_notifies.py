"""Deleting a test tells everyone who lists it, not only students with a mark.

Only students who already had a grade were notified, so everyone else's
Tests list kept the deleted test and Start opened "Test not found". Everyone
who lists it is the test's grade (students and parents) and staff; it went to
the whole school until 2026-12-12.
"""
import inspect


def test_delete_publishes_status_change_to_the_grade_and_staff():
    from app.routers import teacher
    src = inspect.getsource(teacher.delete_test)
    assert "publish_to_grade(" in src and "include_staff=True" in src
    assert '"test_status_changed"' in src
    # The school and grade are read before the row is deleted and expired.
    assert src.index("test.school_id, test.grade") < src.index("await db.delete(test)")
