"""A pending parent with a linked child can't be rejected on its own.

Approving a student leaves their parent pending, so the parent sits in the
Pending list. Rejecting it there hard-deleted it, and the child's link
(SET NULL) went with it: an approved student with no parent. The bulk
reject already skips these parents; the single reject now refuses.
"""
import inspect


def test_single_reject_checks_a_parent_for_children_before_deleting():
    from app.routers import admin   # lazily: see test_fee_payment_race
    src = inspect.getsource(admin.delete_pending_user)
    guard = src.index("if user.role == UserRole.parent:")
    assert "StudentProfile.parent_user_id == user.id" in src[guard:]
    assert "User.deleted_at.is_(None)" in src[guard:]
    assert guard < src.index("await db.delete(user)")
    assert "can't be rejected on its own" in src
