"""The admin's Role menu only re-files a fresh account; it refuses when the
account still has links or records in its current role."""
import inspect

from app.core.role_change import RECORDS, block_message


def test_parent_with_children_is_refused():
    msg = block_message("parent", "mum", linked_children=["a8", "b8"],
                        has_parent=False, has_records=False)
    assert "parent of a8, b8" in msg and "those children" in msg


def test_student_linked_to_a_parent_is_refused():
    msg = block_message("student", "kid", linked_children=[], has_parent=True,
                        has_records=False)
    assert "Clear the parent username" in msg


def test_account_with_records_is_refused():
    msg = block_message("teacher", "t1", linked_children=[], has_parent=False,
                        has_records=True)
    assert "Revoke this account" in msg and "timetable periods" in msg


def test_fresh_account_may_change():
    for role in ("parent", "student", "teacher"):
        assert block_message(role, "x", linked_children=[], has_parent=False,
                             has_records=False) is None


def test_record_tables_cover_the_obvious_ones():
    assert ("grades", "student_id") in RECORDS["student"]
    assert ("attendance", "student_id") in RECORDS["student"]
    assert ("tests", "teacher_id") in RECORDS["teacher"]
    assert ("timetable_slots", "teacher_id") in RECORDS["teacher"]
    # Names are interpolated into SQL, so they must stay plain identifiers.
    for pairs in RECORDS.values():
        for table, column in pairs:
            assert table.replace("_", "").isalpha() and column.replace("_", "").isalpha()


def test_editor_checks_before_swapping_profiles():
    from app.routers import admin
    src = inspect.getsource(admin.edit_user)
    assert src.index("role_change_block(") < src.index("# Remove old profile")
