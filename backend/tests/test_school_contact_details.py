"""A school's contact email and phone are checked (QA 2026-12-20): "not an email"
was saved without a word."""

import pytest
from pydantic import ValidationError

from app.schemas.school import SchoolCreate, SchoolUpdate

MODELS = [lambda **k: SchoolCreate(name="Greenwood", **k), SchoolUpdate]


@pytest.mark.parametrize("make", MODELS)
@pytest.mark.parametrize("bad", [{"contact_email": "not an email"},
                                 {"contact_phone": "-------"}])
def test_bad_contact_is_refused(make, bad):
    with pytest.raises(ValidationError):
        make(**bad)


@pytest.mark.parametrize("make", MODELS)
def test_good_or_blank_contact_is_kept(make):
    s = make(contact_email=" office@greenwood.test ", contact_phone="+91 98765 43210")
    assert s.contact_email == "office@greenwood.test"
    assert s.contact_phone == "+91 98765 43210"
    assert make(contact_email="", contact_phone="").contact_email == ""
