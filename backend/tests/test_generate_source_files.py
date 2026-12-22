"""Chapter files attached to test generation are checked first (QA 2026-12-17).

They had no type, size or count check: any bytes were stored under the
extension the filename claimed and sent to Claude. Bad files must be refused
before the rate limit, storage or the paid call.
"""
import asyncio
import inspect
import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, UploadFile

from app.routers import teacher


async def _listed(db, school_id, grade, subject):
    """Stands in for the check against the school's subject list."""
    return subject


def _file(data: bytes, name: str) -> UploadFile:
    return UploadFile(file=io.BytesIO(data), filename=name, size=len(data))


@pytest.fixture
def call(monkeypatch):
    async def offered(*a, **k):
        return None

    async def no_ai(*a, **k):
        raise AssertionError("the paid call must not be reached")

    async def no_store(*a, **k):
        raise AssertionError("nothing may be stored")

    monkeypatch.setattr(teacher, "require_grade_offered", offered)
    monkeypatch.setattr(teacher, "require_subject", _listed)
    monkeypatch.setattr(teacher.ai_service, "generate_test_questions", no_ai)
    monkeypatch.setattr(teacher.storage_service, "upload_file", no_store)

    def run(files):
        kw = dict(title="T", grade=9, subject="Mathematics", chapter="Ch 1",
                  test_type="online", mcq_count=1, fill_blank_count=0,
                  true_false_count=0, match_following_count=0, vsa_count=0,
                  short_answer_count=0, long_answer_count=0, diagram_count=0,
                  include_numericals=False, time_limit_minutes=None,
                  use_database=False, src_pct_p=20, src_pct_e=20, src_pct_np=20,
                  src_pct_ne=20, src_pct_ai=20, source_files=files, db=None,
                  current_teacher=SimpleNamespace(id=1, school_id=1))
        with pytest.raises(HTTPException) as exc:
            asyncio.run(teacher.generate_test(**kw))
        return exc.value

    return run


def test_html_named_pdf_is_refused(call):
    assert call([_file(b"<html><script>x</script></html>", "chapter.pdf")]).status_code == 415


def test_unknown_type_is_refused(call):
    assert call([_file(b"MZ\x90\x00" * 10, "chapter.exe")]).status_code == 415


def test_too_many_files_are_refused(call):
    pdf = b"%PDF-1.4\n%%EOF\n"
    err = call([_file(pdf, f"c{i}.pdf") for i in range(4)])
    assert err.status_code == 422 and "at most 3" in err.detail


def test_oversize_file_is_refused(call):
    big = _file(b"%PDF-1.4\n" + b"0" * 10, "big.pdf")
    big.size = 26 * 1024 * 1024
    assert call([big]).status_code == 413


def test_file_checks_come_before_rate_limit_and_ai():
    src = inspect.getsource(teacher.generate_test)
    assert src.index("validate_document(") < src.index("rate_limit:ai_gen:test:")
    assert src.index("validate_document(") < src.index("ai_service.generate_test_questions")
    assert "source_file.filename.rsplit" not in src  # the stored name no longer trusts the filename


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
def storage(monkeypatch):
    calls = []

    async def prefix(bucket, p):
        calls.append(("prefix", bucket, p))

    async def one(bucket, key):
        calls.append(("file", bucket, key))

    monkeypatch.setattr(teacher.storage_service, "delete_prefix", prefix)
    monkeypatch.setattr(teacher.storage_service, "delete_file", one)
    monkeypatch.setattr(teacher.settings, "MINIO_BUCKET_TESTS", "mindforge-tests", raising=False)
    return calls


def test_deleted_test_removes_its_pdfs_and_chapter_file(storage):
    asyncio.run(teacher._delete_test_files(_DB(), 7, "mindforge-tests/sources/3/a.pdf"))
    assert ("prefix", "mindforge-pdfs", "offline_tests/7/") in storage
    assert ("file", "mindforge-tests", "sources/3/a.pdf") in storage


def test_shared_or_foreign_files_are_kept(storage):
    asyncio.run(teacher._delete_test_files(_DB(still_used=8), 7, "mindforge-tests/sources/3/a.pdf"))
    asyncio.run(teacher._delete_test_files(_DB(), 7, "mindforge-pdfs/offline_tests/7/test_paper.pdf"))
    asyncio.run(teacher._delete_test_files(_DB(), 7, None))
    assert [c for c in storage if c[0] == "file"] == []


def test_attached_files_are_not_stored():
    import inspect
    src = inspect.getsource(teacher.generate_test)
    assert "chapter_files.extend(checked_sources)" in src
    assert "MINIO_BUCKET_TESTS" not in src
