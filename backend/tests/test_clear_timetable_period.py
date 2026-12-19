"""Taking one period off a day (QA 2026-12-19).

The editor skipped a period set back to None and still said "Timetable saved",
so the only way to remove one was to delete the whole day.
"""
import asyncio
from datetime import timedelta
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from fastapi import HTTPException
from sqlalchemy.orm import declarative_base


# conftest replaces the models' base class, so SQL needs a mapped stand-in.
class _Slot(declarative_base()):
    __tablename__ = "timetable_slots"
    id = sa.Column(sa.Integer, primary_key=True)
    school_id = sa.Column(sa.Integer)
    grade = sa.Column(sa.Integer)
    slot_date = sa.Column(sa.Date)
    period_number = sa.Column(sa.Integer)
    subject = sa.Column(sa.String)
    teacher_id = sa.Column(sa.Integer)
    is_holiday = sa.Column(sa.Boolean)
    comment = sa.Column(sa.String)


class _Result:
    def __init__(self, rowcount=0, row=None):
        self.rowcount, self.row = rowcount, row

    def scalar_one_or_none(self):
        return self.row


class _DB:
    def __init__(self, *results):
        self.results, self.sql, self.commits = list(results), [], 0

    async def execute(self, stmt, *_):
        self.sql.append(str(stmt))
        return self.results.pop(0)

    async def commit(self):
        self.commits += 1


def _clear(monkeypatch, db):
    from app.core.school_time import school_today
    from app.routers import teacher   # lazily: see test_fee_payment_race
    from app.schemas.timetable import TimetablePeriodClear

    sent = []

    async def no_holiday(*a, **k):
        return False

    async def nothing(*a, **k):
        return None

    async def publish(*a, **k):
        sent.append(k["payload"])

    monkeypatch.setattr(teacher, "TimetableSlot", _Slot)
    monkeypatch.setattr(teacher, "is_holiday", no_holiday)
    monkeypatch.setattr(teacher, "sync_attendance_xp", nothing)
    monkeypatch.setattr(teacher, "publish_to_grade", publish)
    payload = TimetablePeriodClear(
        grade=9, slot_date=school_today() + timedelta(days=1), period_number=2,
        expected={"exists": True, "subject": "Physics", "teacher_id": 5})
    result = asyncio.run(teacher.clear_timetable_period(
        payload=payload, db=db, current_teacher=SimpleNamespace(id=1, school_id=7)))
    return result, sent


def test_clears_the_period_and_tells_open_screens(monkeypatch):
    db = _DB(_Result(rowcount=1))
    result, sent = _clear(monkeypatch, db)
    assert result == {"cleared": True} and db.commits == 1
    assert sent[0]["event"] == "timetable_updated" and sent[0]["grade"] == 9
    for part in ("school_id", "grade", "slot_date", "period_number", "subject",
                 "teacher_id IS NOT DISTINCT FROM"):
        assert part in db.sql[0]


def test_already_gone_is_not_an_error(monkeypatch):
    result, sent = _clear(monkeypatch, _DB(_Result(), _Result()))
    assert result == {"cleared": False} and not sent


def test_a_period_someone_else_changed_is_kept(monkeypatch):
    theirs = SimpleNamespace(
        id=3, grade=9, slot_date="2026-12-21", period_number=2, subject="Biology",
        teacher_id=6, start_time=None, end_time=None, is_holiday=False,
        comment=None, teacher_username=None)
    with pytest.raises(HTTPException) as e:
        _clear(monkeypatch, _DB(_Result(), _Result(row=theirs)))
    assert e.value.status_code == 409
    assert e.value.detail["code"] == "timetable_slot_changed"
    assert e.value.detail["current"]["subject"] == "Biology"
