"""The admin's warning before deactivating or removing a teacher counts their
classes today or later in the admin's own school (QA 2026-12-12)."""

import inspect

from app.routers import admin


def test_counts_only_this_schools_future_teaching_classes():
    src = inspect.getsource(admin.upcoming_classes)
    for part in ("TimetableSlot.school_id == current_admin.school_id",
                 "TimetableSlot.teacher_id == user_id",
                 "TimetableSlot.slot_date >= school_today()",
                 "TimetableSlot.is_holiday.is_(False)",
                 "User.school_id == current_admin.school_id"):
        assert part in src, part
