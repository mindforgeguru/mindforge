import pytest

from app.schemas.user import _check_phone


@pytest.mark.parametrize("ok", ["9876543210", "+91 98765 43210", "098765-43210", "(022) 2345 6789", "+1 (555) 010-9999", "  9876543210  ", ""])
def test_accepted(ok):
    assert _check_phone(ok) == ok.strip()


@pytest.mark.parametrize("bad", ["-------", "+++++++", "((( )))", "12345", "98765+43210", "९८७६५४३२१०",
                                 "1234567890123456", "9876543210ext5", "+91 98765 43210 00000"])
def test_refused(bad):
    with pytest.raises(ValueError):
        _check_phone(bad)
