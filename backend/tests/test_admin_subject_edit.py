"""The admin's user editor checks subjects like sign-up does, but keeps names
a teacher already had from before subjects were checked."""
import inspect

import pytest
from pydantic import ValidationError

from app.schemas.user import AdminUserEdit, UserRegisterRequest, check_teachable_subjects_edit


def test_new_names_must_be_real_subjects():
    with pytest.raises(ValueError, match="Unknown subject: Astrology"):
        check_teachable_subjects_edit(["Physics", "Astrology"], ["Physics"])


def test_blank_is_refused():
    with pytest.raises(ValueError, match="blank"):
        check_teachable_subjects_edit([" "], [])


def test_aliases_normalised_and_deduplicated():
    assert check_teachable_subjects_edit(["maths", "Mathematics", "physics"], []) == [
        "Mathematics", "Physics"]


def test_names_already_on_the_profile_are_kept():
    assert check_teachable_subjects_edit(
        ["English Literature", "Chemistry"], ["English Literature"]) == [
        "English Literature", "Chemistry"]


def test_a_dropped_legacy_name_cannot_come_back():
    with pytest.raises(ValueError):
        check_teachable_subjects_edit(["English Literature"], ["Physics"])


def test_student_optional_subjects_checked_on_edit():
    with pytest.raises(ValidationError):
        AdminUserEdit(additional_subjects=["Astrology"])
    assert AdminUserEdit(additional_subjects=["computer"]).additional_subjects == ["computer"]


def test_sign_up_stays_strict():
    with pytest.raises(ValidationError):
        UserRegisterRequest(username="t_x", mpin="739104", role="teacher",
                            teachable_subjects=["English Literature"])


def test_editor_uses_the_check():
    from app.routers import admin
    assert "check_teachable_subjects_edit(" in inspect.getsource(admin.edit_user)
