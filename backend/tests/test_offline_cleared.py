"""Clearing a student's offline mark removes it instead of being skipped."""
import inspect

import pytest
from pydantic import ValidationError

from app.schemas.test import OfflineGradesBulk


def test_cleared_defaults_to_empty():
    assert OfflineGradesBulk(grades=[]).cleared == []


def test_cleared_alone_is_allowed():
    assert OfflineGradesBulk(grades=[], cleared=[5]).cleared == [5]


def test_student_cannot_be_marked_and_cleared():
    with pytest.raises(ValidationError, match="both marked and cleared"):
        OfflineGradesBulk(grades=[{"student_id": 5, "marks_obtained": 3}], cleared=[5])


def test_save_deletes_and_announces_cleared_marks():
    from app.routers import teacher
    src = inspect.getsource(teacher.save_offline_grades)
    assert "+ list(payload.cleared)" in src          # checked and deleted with the rest
    assert '"grade_deleted"' in src and '"child_grade_deleted"' in src
