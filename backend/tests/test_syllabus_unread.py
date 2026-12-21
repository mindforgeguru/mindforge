"""A syllabus scan that finds nothing keeps the old syllabus (QA 2026-12-21).

With Claude down (or a file with no chapter list) the scan returned [], and
the upload still deleted the teacher's working syllabus and saved an empty
one, answering 200; the app said the chapters were extracted.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.routers import database_router as dr


def _upload(chapters):
    db = MagicMock()
    db.commit = AsyncMock()
    db.execute = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    file = SimpleNamespace(filename="syl.pdf", size=10, read=AsyncMock(return_value=b"%PDF"))
    teacher = SimpleNamespace(id=7, school_id=3)
    storage = SimpleNamespace(upload_file=AsyncMock(), delete_file=AsyncMock())
    with patch.object(dr, "_checked_scope", AsyncMock(return_value=("Mathematics", None))), \
         patch.object(dr, "reject_if_oversize"), \
         patch.object(dr, "_enforce_size"), \
         patch.object(dr, "validate_document", return_value="pdf"), \
         patch.object(dr, "storage_service", storage), \
         patch.object(dr.ai_service, "scan_syllabus", AsyncMock(return_value=chapters)):
        try:
            result = asyncio.run(dr.upload_syllabus(
                file=file, grade=9, subject="Mathematics", db=db, current_user=teacher))
        except HTTPException as e:
            result = e
    return result, db, storage


@pytest.mark.parametrize("chapters", [[], None])
def test_nothing_read_keeps_the_old_syllabus_and_removes_the_new_file(chapters):
    result, db, storage = _upload(chapters)
    assert isinstance(result, HTTPException) and result.status_code == 422
    assert "wasn't changed" in result.detail
    # Only the connection-release commit before the scan: no lookup, no delete.
    db.execute.assert_not_called()
    db.add.assert_not_called()
    uploaded_key = storage.upload_file.await_args.args[1]
    storage.delete_file.assert_awaited_once_with(dr.BUCKET, uploaded_key)


def test_a_read_syllabus_is_still_saved():
    db_rows = MagicMock()
    db_rows.scalars.return_value.all.return_value = [SimpleNamespace(file_key="syllabus/7/old.pdf")]
    # The query builders are stubbed: this checks the flow, not the SQL.
    entry = MagicMock(side_effect=lambda **kw: SimpleNamespace(**kw))
    with patch.object(dr, "_syllabus_dict", side_effect=lambda r: {"chapters": r.chapters}), \
         patch.object(dr, "select", MagicMock()), patch.object(dr, "SyllabusEntry", entry):
        db = MagicMock()
        db.commit = AsyncMock()
        db.execute = AsyncMock(return_value=db_rows)
        db.flush = AsyncMock()
        db.delete = AsyncMock()
        order = []
        db.commit = AsyncMock(side_effect=lambda: order.append("commit"))
        db.refresh = AsyncMock()
        file = SimpleNamespace(filename="syl.pdf", size=10, read=AsyncMock(return_value=b"%PDF"))
        storage = SimpleNamespace(
            upload_file=AsyncMock(),
            delete_file=AsyncMock(side_effect=lambda b, k: order.append(("delete", k))))
        with patch.object(dr, "_checked_scope", AsyncMock(return_value=("Mathematics", None))), \
             patch.object(dr, "reject_if_oversize"), \
             patch.object(dr, "_enforce_size"), \
             patch.object(dr, "validate_document", return_value="pdf"), \
             patch.object(dr, "storage_service", storage), \
             patch.object(dr.ai_service, "scan_syllabus",
                          AsyncMock(return_value=["Number Systems", "Polynomials"])):
            out = asyncio.run(dr.upload_syllabus(
                file=file, grade=9, subject="Mathematics", db=db,
                current_user=SimpleNamespace(id=7, school_id=3)))
    assert out == {"chapters": ["Number Systems", "Polynomials"]}
    db.add.assert_called_once()
    # The replaced file goes after the final commit, never before it.
    assert order[-2:] == ["commit", ("delete", "syllabus/7/old.pdf")]


def test_chapter_names_merge_however_they_were_typed():
    docs = MagicMock()
    docs.all.return_value = [("polynomials ",), ("Linear  Equations",), ("Circles",)]
    syl = MagicMock()
    syl.scalar_one_or_none.return_value = SimpleNamespace(
        chapters=["Polynomials", "Linear Equations", "Number Systems"])
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[docs, syl])
    with patch.object(dr, "select", MagicMock()):
        out = asyncio.run(dr.list_chapter_names(
            grade=9, subject="Mathematics", db=db,
            current_user=SimpleNamespace(id=7)))
    assert out == [
        {"name": "Circles", "has_pdf": True},
        {"name": "Linear Equations", "has_pdf": True},
        {"name": "Number Systems", "has_pdf": False},
        {"name": "Polynomials", "has_pdf": True},
    ]
