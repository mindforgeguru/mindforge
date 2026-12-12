"""Dropping a grade removes its timetable from today on (QA 2026-12-12).

Its future periods stayed, kept blocking their teachers, and couldn't be
cleared because the timetable screen no longer offers that grade.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.routers import admin


def _run(before, requested, cut_rows=2):
    school = SimpleNamespace(id=1, grades_offered=list(before))
    def result(scalar=None, rows=None, rowcount=0):
        r = MagicMock(); r.scalar_one.return_value = scalar
        r.all.return_value = rows or []; r.rowcount = rowcount
        return r
    db = MagicMock(); db.commit = AsyncMock()
    results = [result(scalar=school), result(rows=[])]
    if set(before) - set(requested):
        results.append(result(rowcount=cut_rows))
    db.execute = AsyncMock(side_effect=results)
    delete, publish, audit = MagicMock(), AsyncMock(), AsyncMock()
    with patch.object(admin, "select", MagicMock()), \
         patch.object(admin, "sqlfunc", MagicMock()), \
         patch.object(admin, "delete", delete), \
         patch.object(admin, "publish_to_grade", publish), \
         patch.object(admin, "_audit", audit), \
         patch.object(admin, "school_today", MagicMock()):
        out = asyncio.run(admin.update_school_grades(
            SimpleNamespace(grades=requested), db, SimpleNamespace(id=9, school_id=1)))
    return out, delete, publish, audit


def test_dropping_a_grade_cuts_its_future_periods_and_tells_screens():
    out, delete, publish, audit = _run([8, 9, 10], [8, 9])
    assert out == {"grades_offered": [8, 9]}
    delete.assert_called_once()
    assert publish.await_args.kwargs["grade"] == 10
    assert audit.await_args.args[-1]["future_slots_removed"] == 2


def test_adding_a_grade_cuts_nothing():
    out, delete, publish, audit = _run([8, 9], [8, 9, 10])
    assert out == {"grades_offered": [8, 9, 10]}
    delete.assert_not_called()
    publish.assert_not_awaited()
