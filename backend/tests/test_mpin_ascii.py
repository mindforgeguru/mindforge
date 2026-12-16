"""MPINs are ASCII digits: the app's keypad can't type full-width ones."""
import pytest


def test_fullwidth_digits_refused():
    from app.schemas.user import _validate_mpin_format, _validate_strong_mpin
    for v in ("１３５７９０", "١٣٥٧٩٠", "१३५७९०"):
        with pytest.raises(ValueError):
            _validate_mpin_format(v)
        with pytest.raises(ValueError):
            _validate_strong_mpin(v)
    assert _validate_strong_mpin("135790") == "135790"


def test_validation_errors_do_not_echo_mpins():
    from app.core.error_handlers import _redact_secrets
    errs = [
        {"loc": ("body", "new_mpin"), "msg": "bad", "input": "１３５７９０"},
        {"loc": ("body", "parent_mpin"), "msg": "bad", "input": "123456"},
        {"loc": ("body", "username"), "msg": "bad", "input": "aa"},
        {"loc": ("body",), "msg": "missing"},
    ]
    out = _redact_secrets(errs)
    assert out[0]["input"] == "***" and out[1]["input"] == "***"
    assert out[2]["input"] == "aa"
    assert "input" not in out[3]


def test_missing_field_errors_mask_secrets_in_the_body():
    from app.core.error_handlers import _redact_secrets
    out = _redact_secrets([{"loc": ("body", "username"), "msg": "Field required",
                            "input": {"mpin": "135790", "school_id": 1,
                                      "nested": [{"parent_mpin": "246810"}]}}])
    assert out[0]["input"] == {"mpin": "***", "school_id": 1,
                               "nested": [{"parent_mpin": "***"}]}
