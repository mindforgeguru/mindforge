"""One syllabus per teacher, grade and subject (QA 2026-12-12).

Two uploads at once both inserted, and every later upload for that grade and
subject then failed (MultipleResultsFound).
"""

import importlib.util
import inspect
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.routers import database_router

MIGRATION = Path(__file__).resolve().parents[1] / "alembic/versions/047_one_syllabus.py"


def test_migration_keeps_newest_then_makes_it_a_rule():
    spec = importlib.util.spec_from_file_location("m047", MIGRATION)
    m = importlib.util.module_from_spec(spec)
    calls = []
    with patch.dict("sys.modules", {"alembic": MagicMock()}):
        spec.loader.exec_module(m)
    m.op = MagicMock(execute=calls.append)
    m.upgrade()
    assert m.down_revision == "046"
    assert "keep.id > s.id" in calls[0]
    assert "(teacher_id, grade, subject)" in calls[1]


def test_upload_locks_then_replaces_every_old_row():
    src = inspect.getsource(database_router.upload_syllabus)
    lock = src.index("with_for_update()")
    assert lock < src.index("select(SyllabusEntry)")      # lock before looking
    assert lock > src.index("scan_syllabus")             # but after the slow AI scan
    assert "scalars().all()" in src and "scalar_one_or_none" not in src


def test_deleting_a_syllabus_removes_its_file_after_the_commit():
    src = inspect.getsource(database_router.delete_syllabus)
    assert "delete_file" in src
    assert src.index("await db.commit()") < src.index("delete_file")
