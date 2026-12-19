"""The admin's Pending Approval list carries the grade, family and subjects each
person signed up with. It sent only the name, role and phone, so a student was
approved without the admin seeing their grade or parent (QA 2026-12-19)."""
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock

from app.models.user import UserRole
from app.routers import admin


def _user(id, name, role):
    return NS(id=id, username=name, role=role, is_active=True, is_approved=False,
              created_at=datetime(2026, 12, 19, tzinfo=timezone.utc), deleted_at=None,
              phone=None, email=None)


def test_pending_rows_carry_the_sign_up_details(monkeypatch):
    for name in ("select", "User", "StudentProfile", "TeacherProfile"):
        monkeypatch.setattr(admin, name, MagicMock())
    asha = _user(1, "asha", UserRole.student)
    meera = _user(2, "meera", UserRole.parent)
    rao = _user(3, "rao", UserRole.teacher)
    prof = NS(grade=9, parent_user_id=2, additional_subjects=["economics"])

    def result(rows):
        r = MagicMock()
        r.all.return_value = rows
        r.scalars.return_value.all.return_value = rows
        return r
    db = NS(execute=AsyncMock(side_effect=[
        result([(asha, prof), (meera, None), (rao, None)]),   # the list itself
        result([meera]),                                      # parents' names
        result([(asha, prof)]),                               # parents' children
        result([NS(user_id=3, teachable_subjects=["Physics"])]),
    ]))
    out = asyncio.run(admin.get_pending_users(db=db, current_admin=NS(school_id=1)))
    student, parent, teacher = out
    assert (student.grade, student.parent_username, student.additional_subjects) == (
        9, "meera", ["economics"])
    assert parent.student_usernames == ["asha"]
    assert teacher.teachable_subjects == ["Physics"]
