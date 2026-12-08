"""XP awards and take-backs that race must not roll the caller's session back.

Four simultaneous attendance saves: one award won, the others hit the unique
key, and award_xp's rollback expired every loaded row, so the route's next
read of current_teacher.school_id raised MissingGreenlet (500). Awards for
one student already wait on that student's locked XP row, so checking again
after the lock sees the winner and returns without any rollback. revoke_xp
read the awards before locking, so two at once could both subtract.
"""
import inspect

from app.services import xp_service


def test_award_rechecks_for_an_existing_award_under_the_lock():
    src = inspect.getsource(xp_service.award_xp)
    lock = src.index("for_update=True")
    after = src[lock:]
    assert "XPTransaction.reference_id == reference_id" in after
    assert after.index("XPTransaction.reference_id == reference_id") < after.index("db.add(txn)")


def test_revoke_reads_the_awards_after_locking():
    src = inspect.getsource(xp_service.revoke_xp)
    lock = src.index("for_update=True")
    # The awards it deletes are read under the lock, not before it.
    after = src[lock:]
    assert "populate_existing=True" in after
    assert after.index("populate_existing=True") < after.index("db.delete(t)")
