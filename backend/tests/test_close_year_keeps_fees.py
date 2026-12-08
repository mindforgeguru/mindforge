"""Close Year keeps the fee structure, as its dialog says.

Fees are stored per academic year and Close Year copied none, so the new
year opened with no fees: students saw "fee not set" and the admin's Fees
list was empty, while the setup road still showed Fee Details as done.
"""
import inspect
from types import SimpleNamespace as FS

from app.core.fee_math import fees_to_carry


def _fs(year, grade, base):
    return FS(academic_year=year, grade=grade, base_amount=base)


def test_each_grade_carries_its_latest_fee():
    got = fees_to_carry([
        _fs("2026-27", 8, 900), _fs("2027-28", 8, 1000),
        _fs("2026-27", 9, 1100),          # grade 9 not set in 2027-28
    ], "2028-29")
    assert [(f.grade, f.base_amount) for f in got] == [(8, 1000), (9, 1100)]


def test_a_grade_the_new_year_already_has_is_left_alone():
    got = fees_to_carry([_fs("2027-28", 8, 1000), _fs("2028-29", 8, 1200)], "2028-29")
    assert got == []


def test_no_fees_anywhere_carries_nothing():
    assert fees_to_carry([], "2028-29") == []


def test_close_year_adds_the_carried_fees():
    from app.routers import admin   # lazily: see test_fee_payment_race
    src = inspect.getsource(admin.start_new_academic_year)
    assert "fees_to_carry(" in src
    assert src.index("fees_to_carry(") < src.index("await db.commit()")
    assert "academic_year=new_label" in src
