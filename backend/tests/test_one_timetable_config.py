"""One timetable configuration per school (QA 2026-12-12).

Two first-time saves at once each created one; with two, every student's and
parent's timetable failed (MultipleResultsFound).
"""

import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.routers import admin

MIGRATION = Path(__file__).resolve().parents[1] / "alembic/versions/046_one_timetable_config.py"


def test_migration_keeps_newest_then_makes_it_a_rule():
    spec = importlib.util.spec_from_file_location("m046", MIGRATION)
    m = importlib.util.module_from_spec(spec)
    calls = []
    with patch.dict("sys.modules", {"alembic": MagicMock(op=MagicMock(execute=calls.append))}):
        spec.loader.exec_module(m)
        m.op = MagicMock(execute=calls.append)
        m.upgrade()
    assert m.down_revision == "045"
    assert "keep.id > c.id" in calls[0]          # older duplicates go
    assert "UNIQUE INDEX" in calls[1] and "(school_id)" in calls[1]


def test_save_locks_the_school_before_looking():
    query = MagicMock(); query.where.return_value = query
    query.with_for_update.return_value = query; query.order_by.return_value = query
    db = MagicMock(); db.execute = AsyncMock(side_effect=RuntimeError("stop"))
    with patch.object(admin, "select", MagicMock(return_value=query)):
        try:
            asyncio.run(admin.update_timetable_config(
                SimpleNamespace(periods_per_day=6, enable_weekends=False, period_times=None),
                db, SimpleNamespace(id=1, school_id=1)))
        except RuntimeError:
            pass
    query.with_for_update.assert_called_once()   # the first query is the lock
