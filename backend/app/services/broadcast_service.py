"""Deleting a broadcast (shared by the teacher and admin routes)."""
import logging

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.broadcast_policy import can_delete_broadcast
from app.models.homework import Broadcast
from app.models.user import User
from app.services.realtime_service import publish_to_grade, publish_to_school

# Teacher and admin broadcast lists send this many per page (newest first).
BROADCAST_PAGE_SIZE = 200

_audit = logging.getLogger("security.audit")


async def delete_broadcast(db: AsyncSession, broadcast_id: int, actor: User) -> None:
    bc = (await db.execute(
        select(Broadcast).where(
            Broadcast.id == broadcast_id,
            Broadcast.school_id == actor.school_id,
        )
    )).scalar_one_or_none()
    if bc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Broadcast not found.")
    role = actor.role.value if hasattr(actor.role, "value") else str(actor.role)
    if not can_delete_broadcast(actor_role=role, actor_id=actor.id,
                                actor_school_id=actor.school_id,
                                sender_id=bc.sender_id,
                                broadcast_school_id=bc.school_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the teacher who sent this, or the admin, can delete it.",
        )
    target_type, target_grade, school_id = bc.target_type, bc.target_grade, bc.school_id
    await db.delete(bc)
    await db.commit()
    _audit.warning("Broadcast deleted id=%s by user_id=%s role=%s sender_id=%s",
                   broadcast_id, actor.id, role, bc.sender_id)

    # Same audience as the send, and the same event name, so every client that
    # refreshes its lists on a new broadcast drops this one too.
    payload = {"event": "message_broadcast", "broadcast_id": broadcast_id,
               "deleted": True}
    if target_type == "grade" and target_grade is not None:
        await publish_to_grade(db, school_id=school_id, grade=target_grade,
                               include_staff=True, payload=payload)
    else:
        await publish_to_school(db, school_id=school_id, payload=payload)
