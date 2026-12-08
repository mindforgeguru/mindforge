"""Deleting a test tells the whole school, not only students with a mark.

Only students who already had a grade were notified, so everyone else's
Tests list kept the deleted test and Start opened "Test not found".
"""
import inspect


def test_delete_publishes_status_change_to_the_school():
    from app.routers import teacher
    src = inspect.getsource(teacher.delete_test)
    assert "publish_to_school(" in src
    assert '"test_status_changed"' in src
    # The school id is read before the row is deleted and expired.
    assert src.index("school_id = test.school_id") < src.index("await db.delete(test)")
