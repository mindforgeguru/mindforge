"""The admin's user editor checks subjects like sign-up does, but keeps names
a teacher already had from before subjects were checked."""
import inspect

import pytest
from pydantic import ValidationError

from app.core.school_subjects import checked_teachable
from app.schemas.user import AdminUserEdit


def check(new, current):
    return checked_teachable(None, new, keep=current)


def test_new_names_must_be_real_subjects():
    with pytest.raises(ValueError, match="Unknown subject: Astrology"):
        check(["Physics", "Astrology"], ["Physics"])


def test_blank_is_refused():
    with pytest.raises(ValueError, match="blank"):
        check([" "], [])


def test_aliases_normalised_and_deduplicated():
    assert check(["maths", "Mathematics", "physics"], []) == [
        "Mathematics", "Physics"]


def test_names_already_on_the_profile_are_kept():
    assert check(
        ["English Literature", "Chemistry"], ["English Literature"]) == [
        "English Literature", "Chemistry"]


def test_a_dropped_legacy_name_cannot_come_back():
    with pytest.raises(ValueError):
        check(["English Literature"], ["Physics"])


def test_student_optional_subjects_checked_on_edit():
    with pytest.raises(ValidationError):
        AdminUserEdit(additional_subjects=["Astrology"])
    assert AdminUserEdit(additional_subjects=["computer"]).additional_subjects == ["computer"]


def test_editor_uses_the_check():
    from app.routers import admin
    assert "checked_teachable(" in inspect.getsource(admin.edit_user)
