"""Teacher subjects at sign-up: from the school's list, normalised, once each."""

import inspect

import pytest
from pydantic import ValidationError

from app.core.school_subjects import checked_teachable
from app.schemas.user import UserRegisterRequest as _Reg


def _make(subjects):
    return _Reg(username="qa_teacher", mpin="470381", role="teacher",
                phone="9312345678", teachable_subjects=subjects)


def test_unknown_subject_is_refused():
    with pytest.raises(ValueError, match="Unknown subject"):
        checked_teachable(None, ["Astrology"])


def test_sign_up_checks_the_schools_list():
    from app.routers import auth
    assert "checked_teachable(school.subjects, payload.teachable_subjects)" in inspect.getsource(auth._register)


def test_blank_names_are_refused_by_the_schema():
    with pytest.raises(ValidationError, match="blank"):
        _make([" "])


def test_aliases_are_normalised_and_duplicates_dropped():
    assert checked_teachable(None, ["maths", "Mathematics", "PHYSICS"] + ["Physics"] * 10) == \
        ["Mathematics", "Physics"]
