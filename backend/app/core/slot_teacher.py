"""Which teacher a student or parent sees on a timetable period.

A revoked or deactivated teacher stays on the periods they had claimed. The
teacher timetable editor already shows those periods with no teacher (its
picker lists only active, approved teachers), but students and parents kept
seeing the departed teacher's name on tomorrow's Maths. So for today and later
the name is shown only while the teacher is still teaching; past days keep it
as a record of who taught. Reactivating the teacher brings the name back.
"""
from datetime import date

from sqlalchemy import and_, or_


def slot_teacher_join(slot_model, teacher_alias, today: date):
    """Outer-join condition from a TimetableSlot to the teacher to name."""
    return and_(
        slot_model.teacher_id == teacher_alias.id,
        or_(
            slot_model.slot_date < today,
            and_(
                teacher_alias.is_active.is_(True),
                teacher_alias.is_approved.is_(True),
                teacher_alias.deleted_at.is_(None),
            ),
        ),
    )
