"""Is a username already taken in a school, counting look-alikes? (J-03/K-21)

Registration refused a name that differs from an existing one only by case or
a cross-script look-alike (Cyrillic а vs Latin a). Renames and accounts created
by an admin or the owner only checked an exact match, so an admin could become
"AARAV8" or "аarav8" next to a real student. Every place that sets a username
uses this.
"""

from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.username_identity import confusable_skeleton
from app.models.school import School
from app.models.user import User


async def _lock_school_usernames(db: AsyncSession, school_id: int) -> None:
    """Hold the school's row lock until the caller commits.

    The database only stops exact duplicates; look-alikes are checked here, in
    Python. Two renames at once ("Qatwin0" and "qatwin0", QA 2026-12-12) both
    passed and both saved. Sign-up takes the same lock, so every username
    change in a school is checked one at a time.
    """
    await db.execute(select(School.id).where(School.id == school_id).with_for_update())


async def username_taken(db: AsyncSession, school_id: int, username: str,
                         exclude_user_id: Optional[int] = None) -> bool:
    await _lock_school_usernames(db, school_id)
    query = select(User.id, User.username).where(
        User.school_id == school_id, User.deleted_at.is_(None))
    target = confusable_skeleton(username)
    for uid, name in (await db.execute(query)).all():
        if uid != exclude_user_id and confusable_skeleton(name) == target:
            return True
    return False


async def approved_lookalike(db: AsyncSession, school_id: int, username: str,
                             exclude_user_id: Optional[int] = None) -> Optional[str]:
    """The approved account this username looks the same as, if any.

    Approving a request is when an account starts to act, so that is when a
    look-alike matters. Requests filed before the registration check existed
    (``IYER_MATHS``, ``аarav8`` beside real accounts) could otherwise still be
    approved. Only approved accounts count, so two pending requests don't block
    each other; once one is approved, the other is refused.
    """
    await _lock_school_usernames(db, school_id)
    query = select(User.id, User.username).where(
        User.school_id == school_id, User.deleted_at.is_(None),
        User.is_approved == True)  # noqa: E712
    target = confusable_skeleton(username)
    for uid, name in (await db.execute(query)).all():
        if uid != exclude_user_id and confusable_skeleton(name) == target:
            return name
    return None
