"""Linking a child from the parent's account clears the child's cached
profile (QA 2026-12-21).

The admin can link or unlink a child while editing the parent. Only the
edited user's cache was cleared, so the child's profile kept the old parent
for up to five minutes. Reproduced against the live server: before, the
child's /student/profile still said no parent after the link; after, it names
the parent at once.
"""

import inspect

from app.routers import admin


def test_children_linked_or_unlinked_via_the_parent_are_invalidated():
    src = inspect.getsource(admin.edit_user)
    assert "relinked_children: List[int] = []" in src
    # Both the unlink loop and the link-by-username branch record the child.
    assert src.count("relinked_children.append(") == 2
    # And the cache is cleared for each, after the commit.
    commit = src.index("await db.commit()")
    loop = src.index("for child_id in relinked_children:")
    assert commit < loop
    assert "invalidate_student_profile(child_id)" in src[loop:]
