"""Payment options: blank boxes are unset, formats are checked, the QR can't
be set by URL, and families only see options they can pay to."""
import inspect
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.payment_details import payable
from app.schemas.fees import PaymentInfoCreate, PaymentInfoResponse


def test_blank_boxes_are_unset():
    p = PaymentInfoCreate(label="  ", bank_name="", branch=" ", account_holder="",
                          account_number="", ifsc="", upi_id="")
    assert p.model_dump() == {k: None for k in
                              ("label", "bank_name", "branch", "account_holder",
                               "account_number", "ifsc", "upi_id")}


def test_valid_details_are_tidied():
    p = PaymentInfoCreate(ifsc=" hdfc0001234 ", upi_id=" fees@okhdfcbank ",
                          account_number="1234 5678 9012")
    assert p.ifsc == "HDFC0001234"
    assert p.upi_id == "fees@okhdfcbank"
    assert p.account_number == "123456789012"


@pytest.mark.parametrize("field,value", [
    ("ifsc", "HDFC1001"), ("ifsc", "HDFC1001234"), ("ifsc", "HDF00001234"),
    ("upi_id", "schoolfees"), ("upi_id", "fees@"), ("upi_id", "@okaxis"),
    ("account_number", "12AB34"), ("account_number", "1001"),
])
def test_bad_formats_refused(field, value):
    with pytest.raises(ValidationError):
        PaymentInfoCreate(**{field: value})


def test_qr_url_cannot_be_set_by_the_client():
    assert "qr_code_url" not in PaymentInfoCreate.model_fields
    p = PaymentInfoCreate(qr_code_url="https://evil.example/qr.png")
    assert "qr_code_url" not in p.model_dump()


def test_old_blank_rows_read_back_as_unset():
    row = SimpleNamespace(id=1, slot=1, label="", bank_name="SBI", branch="",
                          account_holder="", account_number="", ifsc="", upi_id="",
                          qr_code_url=None, updated_at=datetime.now(timezone.utc))
    r = PaymentInfoResponse.model_validate(row)
    assert r.label is None and r.ifsc is None and r.upi_id is None
    assert r.bank_name == "SBI"
    assert not payable(r)


def test_payable_needs_an_account_upi_or_qr():
    assert payable(SimpleNamespace(account_number="123456", upi_id=None, qr_code_url=None))
    assert payable(SimpleNamespace(account_number=None, upi_id="a@b", qr_code_url=None))
    assert payable(SimpleNamespace(account_number=None, upi_id=None, qr_code_url="https://x"))
    assert not payable(SimpleNamespace(account_number=None, upi_id=None, qr_code_url=None))


def test_family_fee_screens_skip_unpayable_options():
    from app.routers import parent, student
    assert "payable(" in inspect.getsource(parent.get_child_fees)
    assert "payable(" in inspect.getsource(student.get_my_fees)


def test_account_and_ifsc_go_together():
    from types import SimpleNamespace
    from app.core.payment_details import bank_pair_problem
    assert bank_pair_problem({"account_number": "123456789012"}, None)
    assert bank_pair_problem({"ifsc": "SBIN0001234"}, None)
    assert bank_pair_problem({"account_number": "123456789012", "ifsc": "SBIN0001234"}, None) is None
    stored = SimpleNamespace(account_number="123456789012", ifsc="SBIN0001234")
    assert bank_pair_problem({"label": "Main"}, stored) is None
    assert bank_pair_problem({"ifsc": None}, stored)
    assert bank_pair_problem({"account_number": None, "ifsc": None}, stored) is None
