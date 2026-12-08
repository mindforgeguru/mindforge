"""Payments recorded at the same moment can't overpay together.

Two payments of 30,000 on a 42,000 fee, sent at once, each summed the
payments before the other committed and both were stored (60,000). The
overpayment check now locks the grade's fee row first, so the second waits
and its sum includes the first. A fee edit takes the same lock, so cutting
the fee and recording a payment can't each pass against stale figures.
"""
import inspect


def _admin():
    # Imported lazily, like test_fee_below_paid: importing the router at
    # collection loads real reportlab before other files stub it.
    from app.routers import admin
    return admin


def test_overpayment_check_locks_the_fee_row_before_summing():
    src = inspect.getsource(_admin()._refuse_overpayment)
    lock = src.index("with_for_update()")
    assert lock < src.index("sqlfunc.sum(FeePayment.amount)")


def test_record_and_edit_both_run_the_locked_check():
    admin = _admin()
    for fn in (admin.record_fee_payment, admin.update_fee_payment):
        assert "_refuse_overpayment(" in inspect.getsource(fn), fn.__name__


def test_fee_edit_locks_the_same_row():
    src = inspect.getsource(_admin().update_fee_structure)
    assert src.index("with_for_update()") < src.index("_refuse_fee_below_paid(")
