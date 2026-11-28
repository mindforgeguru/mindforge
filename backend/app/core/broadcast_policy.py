"""Who may delete a broadcast.

The sender can take back their own announcement, and the school's admin can
remove any in the school, which also covers teachers who have since left.
Other teachers can't: unlike homework, a broadcast speaks for its sender.
"""


def can_delete_broadcast(*, actor_role: str, actor_id: int, actor_school_id,
                         sender_id: int, broadcast_school_id) -> bool:
    if actor_school_id is None or actor_school_id != broadcast_school_id:
        return False
    if actor_role == "admin":
        return True
    return actor_role == "teacher" and actor_id == sender_id
