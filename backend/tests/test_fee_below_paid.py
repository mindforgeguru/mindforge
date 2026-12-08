"""A grade's fee can't be set below what a student already paid."""
import inspect

from app.core.fee_math import overpaid_under

FEE = {"base_amount": 10000, "economics_fee": 2000, "computer_fee": 0, "ai_fee": 0}


def test_flags_only_students_paid_past_their_own_total():
    got = overpaid_under(FEE, [
        ("paid_over", [], 15000.0),
        ("paid_exact", [], 10000.0),
        ("econ_ok", ["economics"], 12000.0),   # 10,000 + 2,000 economics
        ("econ_over", ["economics"], 12500.0),
        ("none_paid", None, 0.0),
    ])
    assert got == [("paid_over", 10000.0, 15000.0), ("econ_over", 12000.0, 12500.0)]


def test_paise_rounding_is_not_an_overpayment():
    assert overpaid_under(FEE, [("a", [], 10000.004)]) == []


def test_create_and_update_both_check():
    from app.routers import admin
    for fn in (admin.create_fee_structure, admin.update_fee_structure):
        assert "_refuse_fee_below_paid(" in inspect.getsource(fn), fn.__name__
    # Update checks before the new amounts are written to the row.
    src = inspect.getsource(admin.update_fee_structure)
    assert src.index("_refuse_fee_below_paid(") < src.index("setattr(structure")


def test_delete_is_checked_like_a_cut_to_nothing():
    # Deleting a paid fee used to go through where cutting it was refused,
    # leaving "₹600 paid, no fee set" and no refund shown.
    from app.routers import admin
    src = inspect.getsource(admin.delete_fee_structure)
    assert "with_for_update()" in src
    assert "deleting=True" in src
    assert src.index("_refuse_fee_below_paid(") < src.index("db.delete(structure)")
    # With every part at zero, anyone who paid anything is caught.
    zero = {k: 0.0 for k in admin._FEE_PARTS}
    assert overpaid_under(zero, [("paid", [], 600.0), ("none", None, 0.0)]) == [
        ("paid", 0.0, 600.0)]
