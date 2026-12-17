"""The duplicate-request key is claimed only once every check has passed
(2026-12-17). Claimed at the top, a refused fee payment (an overpayment, an
unknown student) used the key up; the admin's corrected retry, sent with the
same key, got 409 "already recorded" and the app cleared the form, though no
payment was saved. Checked live against the running server too."""
import inspect

from app.routers import admin, teacher


def _order(fn, *marks):
    src = inspect.getsource(fn)
    return [src.index(m) for m in marks]


def test_fee_payment_claims_its_key_after_the_checks():
    refuse, claim, commit = _order(
        admin.record_fee_payment,
        "_refuse_overpayment(", "consume_idempotency_key(", "await db.commit()")
    assert refuse < claim < commit
    assert "release_idempotency_key(" in inspect.getsource(admin.record_fee_payment)


def test_attendance_and_marks_claim_their_keys_just_before_saving():
    for fn in (teacher.mark_attendance, teacher.create_grade):
        src = inspect.getsource(fn)
        last_refusal = max(src.rfind("status_code=422"), src.rfind("status_code=404"))
        claim = src.index("consume_idempotency_key(")
        assert last_refusal < claim < src.index("await db.commit()"), fn.__name__
        assert "release_idempotency_key(" in src, fn.__name__
