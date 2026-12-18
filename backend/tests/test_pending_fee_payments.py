"""A payment on a sign-up still waiting for approval could be erased.

Payments are linked to the student with ON DELETE CASCADE, and rejecting a
pending sign-up deletes the user outright, so a payment recorded before the
rejection vanished with it (one such ₹20,000 row existed locally). Payments
now need an approved student; rejecting one sign-up with payments is refused;
reject-all skips them (2026-12-17). Source checks: the conftest stubs the DB.
"""
import inspect


def _admin():
    from app.routers import admin  # lazily, like test_fee_payment_race
    return admin


def test_a_payment_needs_an_approved_student():
    src = inspect.getsource(_admin().record_fee_payment)
    guard = src.index("not student.is_approved")
    assert guard < src.index("_refuse_overpayment(")
    assert guard < src.index("db.add(")


def test_rejecting_one_sign_up_with_payments_is_refused():
    src = inspect.getsource(_admin().delete_pending_user)
    check = src.index("select_from(FeePayment)")
    assert check < src.index("await db.delete(user)")


def test_reject_all_skips_sign_ups_with_payments():
    src = inspect.getsource(_admin().delete_all_pending_users)
    assert "user.id in paid_ids" in src
    assert src.index("paid_ids = ") < src.index("await db.delete(user)")
