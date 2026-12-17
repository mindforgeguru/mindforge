"""Deleting a presentation removes its own upload, never a chapter's file."""
import asyncio

import pytest

from app.routers import presentations as pr


class _Result:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _DB:
    def __init__(self, still_used=None):
        self.still_used = still_used

    async def execute(self, _stmt):
        return _Result(self.still_used)


@pytest.fixture
def deleted(monkeypatch):
    monkeypatch.setattr(pr.settings, "MINIO_BUCKET_PDFS", "mindforge-pdfs", raising=False)
    monkeypatch.setattr(pr.settings, "MINIO_BUCKET_DATABASE", "mindforge-database", raising=False)
    calls = []

    async def fake_delete(bucket, key):
        calls.append((bucket, key))

    monkeypatch.setattr(pr.storage_service, "delete_file", fake_delete)
    return calls


def run(db, key):
    asyncio.run(pr._delete_uploaded_source(db, key))


def test_own_upload_is_deleted(deleted):
    bucket = pr.settings.MINIO_BUCKET_PDFS
    run(_DB(), f"{bucket}/presentations/7/abc.pptx")
    assert deleted == [(bucket, "presentations/7/abc.pptx")]


def test_chapter_file_is_kept(deleted):
    run(_DB(), f"{pr.settings.MINIO_BUCKET_DATABASE}/chapters/9/x.pdf")
    run(_DB(), None)
    assert deleted == []


def test_file_still_used_by_another_row_is_kept(deleted):
    run(_DB(still_used=5), f"{pr.settings.MINIO_BUCKET_PDFS}/presentations/7/abc.pdf")
    assert deleted == []


def test_storage_failure_only_logs(monkeypatch, deleted):
    async def boom(bucket, key):
        raise RuntimeError("minio down")

    monkeypatch.setattr(pr.storage_service, "delete_file", boom)
    run(_DB(), f"{pr.settings.MINIO_BUCKET_PDFS}/presentations/7/abc.pdf")
