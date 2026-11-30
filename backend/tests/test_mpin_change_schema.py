import pytest
from pydantic import ValidationError

from app.schemas.user import AdminMpinUpdate


def test_same_mpin_is_refused():
    with pytest.raises(ValidationError, match="different from your current"):
        AdminMpinUpdate(current_mpin="135792", new_mpin="135792")


def test_a_new_strong_mpin_is_accepted():
    assert AdminMpinUpdate(current_mpin="135792", new_mpin="246813").new_mpin == "246813"
