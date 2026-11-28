from app.core.broadcast_policy import can_delete_broadcast


def _can(role, actor_id=1, school=10, sender=1, bc_school=10):
    return can_delete_broadcast(actor_role=role, actor_id=actor_id,
                                actor_school_id=school, sender_id=sender,
                                broadcast_school_id=bc_school)


def test_sender_can_delete_own():
    assert _can("teacher")


def test_other_teacher_cannot():
    assert not _can("teacher", actor_id=2)


def test_admin_can_delete_any_in_school():
    assert _can("admin", actor_id=99)


def test_never_across_schools():
    assert not _can("admin", bc_school=11)
    assert not _can("teacher", bc_school=11)
    assert not _can("admin", school=None, bc_school=None)


def test_students_and_parents_cannot():
    assert not _can("student")
    assert not _can("parent")
