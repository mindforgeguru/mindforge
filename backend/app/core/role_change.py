"""When the admin may change an account's role in the user editor.

Changing a role swaps the profile row and nothing else. A parent turned into a
teacher stayed linked to their child ("Parent: …" on the student, and
deactivating the child then deactivated the teacher); a student or teacher
turned into something else left their marks, attendance, tests or timetable
periods attached to an account of the wrong kind. So a role can change only
while nothing hangs off the account in its current role: that is the case the
menu is for, a fresh account registered under the wrong role.
"""
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# (table, column) rows that belong to the account in its current role.
RECORDS = {
    "student": (
        ("attendance", "student_id"),
        ("grades", "student_id"),
        ("homework_completions", "student_id"),
        ("test_submissions", "student_id"),
        ("fee_payments", "student_id"),
        ("xp_transactions", "student_id"),
    ),
    "teacher": (
        ("attendance", "teacher_id"),
        ("grades", "teacher_id"),
        ("homework", "teacher_id"),
        ("broadcasts", "sender_id"),
        ("tests", "teacher_id"),
        ("timetable_slots", "teacher_id"),
        ("chapter_presentations", "created_by_teacher_id"),
        ("old_test_papers", "teacher_id"),
        ("chapter_documents", "teacher_id"),
        ("syllabus_entries", "teacher_id"),
    ),
}

_RECORD_WORDS = {
    "student": "marks, attendance, test attempts, payments or XP",
    "teacher": "tests, homework, marks, attendance, announcements, timetable periods or uploads",
}


def block_message(old_role: str, username: str, *, linked_children: list[str],
                  has_parent: bool, has_records: bool) -> Optional[str]:
    """Why this role change is refused, or None if it may go ahead."""
    if old_role == "parent" and linked_children:
        kids = ", ".join(linked_children)
        return (f"{username} is the parent of {kids}. Unlink "
                f"{'that child' if len(linked_children) == 1 else 'those children'} "
                f"first, or keep this account as a parent.")
    if old_role == "student" and has_parent:
        return (f"{username} is linked to a parent account. Clear the parent "
                f"username first, then change the role.")
    if has_records:
        return (f"{username} already has {_RECORD_WORDS[old_role]} as a "
                f"{old_role}, so the role can't change. Revoke this account and "
                f"have them register again with the right role.")
    return None


async def role_change_block(db: AsyncSession, user, old_role: str) -> Optional[str]:
    linked_children: list[str] = []
    has_parent = False
    if old_role == "parent":
        linked_children = list((await db.execute(text(
            "SELECT u.username FROM student_profiles sp JOIN users u ON u.id = sp.user_id "
            "WHERE sp.parent_user_id = :id AND u.deleted_at IS NULL ORDER BY u.username"
        ), {"id": user.id})).scalars())
    if old_role == "student":
        has_parent = (await db.execute(text(
            "SELECT parent_user_id IS NOT NULL FROM student_profiles WHERE user_id = :id"
        ), {"id": user.id})).scalar() or False
    has_records = False
    for table, column in RECORDS.get(old_role, ()):
        # Table and column names come from the constant above, never input.
        if (await db.execute(text(
            f"SELECT EXISTS (SELECT 1 FROM {table} WHERE {column} = :id)"
        ), {"id": user.id})).scalar():
            has_records = True
            break
    return block_message(old_role, user.username, linked_children=linked_children,
                         has_parent=has_parent, has_records=has_records)
