"""An absence corrected to present sends a correction (QA 2026-12-12): the
parent was left with the earlier "absent" alert."""

from app.core.absence_alerts import (
    newly_absent, no_longer_absent, parent_correction_body, student_correction_body,
)


def test_only_students_who_were_absent_get_a_correction():
    # 1 was absent and is now present; 2 was present before (or new); 3 stays absent.
    assert no_longer_absent([1, 2], already_absent=[1, 3]) == [1]


def test_saving_again_unchanged_sends_nothing():
    assert no_longer_absent([1], already_absent=[]) == []
    assert newly_absent([3], already_absent=[3]) == []


def test_messages_name_the_child_for_parents():
    assert "Correction" in student_correction_body("2026-12-12", "6")
    body = parent_correction_body("asha", "2026-12-12", "6")
    assert "asha" in body and "present" in body and "Period 6" in body
    assert parent_correction_body(None, "2026-12-12", "6").startswith("Correction: your child was")
