"""A deck job ends its read transaction before Claude starts (2026-12-17): it
used to keep a pooled connection for the whole job, often many minutes.
Everything is faked; nothing touches the database, storage or Claude."""
import asyncio

from types import SimpleNamespace

from app.services import presentation_service as ps
from app.models.presentation import PresentationStatus


class FakeDB:
    def __init__(self, row):
        self.row, self.open = row, False
        self.log = []

    async def execute(self, *a, **kw):
        self.open = True
        return SimpleNamespace(scalar_one_or_none=lambda: self.row)

    async def commit(self):
        self.open = False
        self.log.append("commit")

    async def rollback(self):
        self.open = False


def test_the_connection_is_released_before_claude_starts(monkeypatch):
    row = SimpleNamespace(id=1, status=PresentationStatus.PROCESSING,
                          source_pdf_key="b/k.pdf", school_id=1, grade=8,
                          subject="Mathematics", chapter_name="Cubes")
    db = FakeDB(row)
    seen = {}

    async def download(bucket, key):
        return b"%PDF-1.4"

    async def board(db_, school_id):
        await db_.execute()
        return "CBSE"

    async def analyze(*a, **kw):
        seen["open_during_ai"] = db.open
        raise RuntimeError("stop here")

    from app.services import storage_service
    monkeypatch.setattr(storage_service, "download_file", download)
    monkeypatch.setattr(ps, "school_board", board)
    monkeypatch.setattr(ps, "analyze_chapter", analyze)
    # The suite stubs the database layer, so models are not mapped.
    query = SimpleNamespace(where=lambda *a: query)
    monkeypatch.setattr(ps, "select", lambda *a: query)

    asyncio.run(ps.run_generation(db, 1))
    assert seen["open_during_ai"] is False
    assert row.status == PresentationStatus.FAILED


def test_a_deck_deleted_during_planning_skips_the_second_paid_call(monkeypatch):
    # 2026-12-18: the slides call still ran (and was paid for) after the
    # teacher deleted the deck mid-plan; its result was thrown away.
    row = SimpleNamespace(id=1, status=PresentationStatus.PROCESSING,
                          source_pdf_key="b/k.pdf", school_id=1, grade=8,
                          subject="Mathematics", chapter_name="Cubes")
    db = FakeDB(row)
    calls = []

    async def download(bucket, key):
        return b"%PDF-1.4"

    async def board(db_, school_id):
        return "CBSE"

    async def analyze(*a, **kw):
        calls.append("analyze")
        db.row = None  # the teacher deletes the deck meanwhile
        return {"outline": [], "recommended_periods": 1, "slides_per_period": 5}

    async def slides(*a, **kw):
        calls.append("slides")
        return []

    from app.services import storage_service
    monkeypatch.setattr(storage_service, "download_file", download)
    monkeypatch.setattr(ps, "school_board", board)
    monkeypatch.setattr(ps, "analyze_chapter", analyze)
    monkeypatch.setattr(ps, "generate_slides", slides)
    query = SimpleNamespace(where=lambda *a: query)
    monkeypatch.setattr(ps, "select", lambda *a: query)

    asyncio.run(ps.run_generation(db, 1))
    assert calls == ["analyze"]
    assert db.open is False
