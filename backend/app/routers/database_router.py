"""
Teacher knowledge-base endpoints.

Three databases:
  /teacher/database/old-tests   — past test papers (AI-classified)
  /teacher/database/chapters    — chapter PDFs (by grade/subject/chapter)
  /teacher/database/syllabus    — syllabus entries (chapter list per grade+subject)
"""

import logging
import uuid
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, UploadFile, File
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, field_validator

from app.core.database import get_db
from app.core.security import get_current_teacher
from app.core.grade_guard import require_grade_offered
from app.core.school_subjects import (
    listed_name, require_subject, school_subjects, stored_subjects,
)
from app.core.upload_scope import checked_chapter
from app.core.subjects import GRADES, normalize_grade, normalize_subject
from app.core.text_clean import clean_text
from app.core.upload_utils import reject_if_oversize, validate_document
from app.models.user import User
from app.models.database_models import OldTestPaper, ChapterDocument, SyllabusEntry
from app.services import ai_service, storage_service
from app.services.realtime_service import publish_to_users
from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()

BUCKET = settings.MINIO_BUCKET_DATABASE

# Per-file size cap for knowledge-base uploads (PDFs/images). Without this an
# authenticated teacher could stream an arbitrarily large body — `file.read()`
# buffers the whole thing into memory → OOM/DoS. nginx caps the request at 50M
# but that protection vanishes if the backend is ever reached directly.
_MAX_DOC_BYTES = 25 * 1024 * 1024  # 25 MB
# Cap the batch size on the multi-file old-tests endpoint so the per-file cap
# can't be multiplied into a huge aggregate upload.
_MAX_FILES_PER_UPLOAD = 20
# Knowledge-base uploads are chapter PDFs and scanned answer sheets. The type is
# decided from the file's bytes, not from its name — see validate_document.
_ALLOWED_DOC_EXTS = {"pdf", "png", "jpg", "webp"}


def _enforce_size(file: UploadFile, data: bytes) -> None:
    """Reject an upload whose buffered body exceeds the per-file cap."""
    if len(data) > _MAX_DOC_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large (max {_MAX_DOC_BYTES // (1024 * 1024)} MB).",
        )


# ─── helpers ─────────────────────────────────────────────────────────────────
#
# `_ext(filename)` used to live here and derived the extension from the upload's
# name. Every call site now uses validate_document, which derives it from the
# bytes instead, so trusting the name is no longer possible by accident.


# ═══════════════════════════════════════════════════════════════════════════════
# OLD TEST PAPERS
# ═══════════════════════════════════════════════════════════════════════════════

async def _checked_scope(db: AsyncSession, school_id, grade: int, subject: str,
                         chapter_name: Optional[str] = None) -> tuple[str, Optional[str]]:
    """Validate an upload's grade, subject and chapter before anything is stored.

    These came in as raw form fields: grade 999, subject "Klingon" and a blank
    chapter were saved, and a chapter over 200 characters failed only at the
    database insert — after the file was already in storage, orphaning it.
    Returns the canonical subject and the trimmed chapter name.
    """
    await require_grade_offered(db, school_id, grade)
    canonical = await require_subject(db, school_id, grade, subject)
    if chapter_name is not None:
        chapter_name = checked_chapter(chapter_name, 200)
    return canonical, chapter_name


def _cut(value, limit: int) -> Optional[str]:
    """An AI-supplied text field, trimmed and cut to its column."""
    if not isinstance(value, str):
        return None
    return value.strip()[:limit] or None


def _stored_filename(name: Optional[str]) -> str:
    """The original filename, cut to the column's 255 characters (keeping the
    extension), so a long name can't fail the insert after the upload."""
    name = name or "unknown"
    if len(name) <= 255:
        return name
    stem, dot, ext = name.rpartition(".")
    if dot and 0 < len(ext) <= 10:
        return stem[: 255 - len(ext) - 1] + "." + ext
    return name[:255]


def _batch_refusal(refused: list, total: int) -> str:
    """Which files were refused and why. With several files the reason alone
    ("That PDF has 312 pages") left the teacher guessing (QA 2026-12-18)."""
    if total == 1:
        return refused[0][1].detail
    lines = [f"“{_stored_filename(name)[:60]}”: {e.detail}" for name, e in refused[:3]]
    if len(refused) > 3:
        rest = len(refused) - 3
        lines.append("1 more file also has a problem." if rest == 1
                     else f"{rest} more files also have problems.")
    return "\n".join(["Nothing was uploaded."] + lines)


@router.post("/old-tests/upload")
async def upload_old_test_paper(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    """
    Upload one or more old test paper files.

    Stores them and returns straight away; AI classification (grade, subject,
    chapter) runs in the background and fills the rows in. Scanning inside the
    request took up to 40s per file against an app that gives up at 120s, so a
    batch of more than a few papers timed out. The app already shows
    "AI classification pending..." until a paper's metadata arrives.
    """
    if len(files) > _MAX_FILES_PER_UPLOAD:
        raise HTTPException(
            status_code=413,
            detail=f"Too many files (max {_MAX_FILES_PER_UPLOAD} per upload).",
        )

    # Check every file before storing any. A bad third file used to fail the
    # request after the first two were already in storage, leaving them there
    # with no row pointing at them.
    checked = []
    refused = []  # (filename, HTTPException)
    for file in files:
        try:
            reject_if_oversize(file, _MAX_DOC_BYTES)
            data = await file.read()
            _enforce_size(file, data)
            # Identify from the bytes. This used to take the extension straight
            # off the filename and hand it to the AI scanner, so the caller
            # chose how their upload was parsed.
            ext = validate_document(data, file.filename or "", _ALLOWED_DOC_EXTS)
        except HTTPException as e:
            refused.append((file.filename, e))
            continue
        checked.append((file.filename, data, ext))
    if refused:
        raise HTTPException(status_code=refused[0][1].status_code,
                            detail=_batch_refusal(refused, len(files)))

    records = []
    to_classify = []
    stored_keys = []
    try:
        for filename, data, ext in checked:
            key = f"old-tests/{current_user.id}/{uuid.uuid4()}.{ext}"
            try:
                await storage_service.upload_file(BUCKET, key, data)
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"MinIO upload failed: {e}")
                raise HTTPException(status_code=500, detail="File storage failed.")
            stored_keys.append(key)

            # The title starts as the filename; it was saved uncut, so a name
            # over 300 characters failed the insert after the upload.
            name = _stored_filename(filename)
            record = OldTestPaper(
                teacher_id=current_user.id,
                file_key=key,
                original_filename=name,
                title=name,
                school_id=current_user.school_id,
            )
            db.add(record)
            await db.flush()
            records.append(record)
            to_classify.append((record.id, key, ext))

        await db.commit()
    except BaseException:
        await db.rollback()
        for key in stored_keys:
            try:
                await storage_service.delete_file(BUCKET, key)
            except Exception as e:
                logger.warning("Couldn't remove %s after a failed upload: %s", key, e)
        raise

    background_tasks.add_task(
        classify_old_test_papers, teacher_id=current_user.id, items=to_classify,
        subjects=await stored_subjects(db, current_user.school_id),
    )
    return [_paper_dict(r) for r in records]


async def classify_old_test_papers(
    teacher_id: int,
    items: List[tuple],
    session_factory=None,
    subjects: Optional[list] = None,
) -> None:
    """Scan each uploaded paper and fill in its metadata.

    `items` is `(paper_id, file_key, ext)`. One paper at a time, each in its own
    session: a scan or a write failing for one paper leaves it unclassified and
    moves on. A paper deleted before its turn is skipped. The teacher is told
    after each one so their list fills in as papers finish.
    """
    if session_factory is None:
        from app.core.database import AsyncSessionLocal
        session_factory = AsyncSessionLocal

    for paper_id, key, ext in items:
        try:
            data = await storage_service.download_file(BUCKET, key)
            # The school's own subjects (Hindi, ...) once its admin has set them.
            own = {"subjects": [s["name"] for s in school_subjects(subjects)]} if subjects else {}
            meta = await ai_service.scan_document_metadata(data, ext, **own) or {}
        except Exception as e:
            logger.warning("Old test paper %s: AI scan failed: %s", paper_id, e)
            continue
        async with session_factory() as db:
            try:
                record = await db.get(OldTestPaper, paper_id)
                if record is None:
                    continue
                if record.grade is not None and record.subject is not None:
                    # The teacher set the details while the scan was running.
                    continue
                # Off-list values would look classified but never match the
                # exact grade + subject filter test generation uses.
                record.grade = normalize_grade(meta.get("grade"))
                record.subject = listed_name(subjects, meta.get("subject"))
                # Cut to the columns: an over-long AI answer failed the save,
                # and the paper silently stayed unclassified.
                record.chapter = _cut(meta.get("chapter"), 200)
                record.title = _cut(meta.get("title"), 300) or record.title
                record.ai_summary = meta.get("summary")
                await db.commit()
            except Exception as e:
                await db.rollback()
                logger.warning("Old test paper %s: saving metadata failed: %s", paper_id, e)
                continue
        try:
            await publish_to_users([teacher_id], {
                "event": "old_test_papers_classified", "paper_id": paper_id,
            })
        except Exception as e:
            logger.warning("Old test paper %s: realtime notify failed: %s", paper_id, e)


@router.get("/old-tests")
async def list_old_test_papers(
    grade: Optional[int] = None,
    subject: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    q = select(OldTestPaper).where(OldTestPaper.teacher_id == current_user.id)
    if grade is not None:
        q = q.where(OldTestPaper.grade == grade)
    if subject:
        q = q.where(OldTestPaper.subject == (normalize_subject(subject) or subject))
    q = q.order_by(OldTestPaper.created_at.desc())
    result = await db.execute(q)
    return [_paper_dict(r) for r in result.scalars().all()]


@router.delete("/old-tests/{paper_id}", status_code=204)
async def delete_old_test_paper(
    paper_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    result = await db.execute(
        select(OldTestPaper).where(
            OldTestPaper.id == paper_id,
            OldTestPaper.teacher_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="Not found.")
    try:
        await storage_service.delete_file(BUCKET, record.file_key)
    except Exception:
        pass
    await db.delete(record)
    await db.commit()


class OldTestPaperDetails(BaseModel):
    """Details a teacher sets by hand. Grade and subject are required: without
    both, test generation never selects the paper."""

    grade: int
    subject: str
    chapter: Optional[str] = None

    @field_validator("grade")
    @classmethod
    def _grade(cls, v: int) -> int:
        if v not in GRADES:
            raise ValueError(f"grade must be one of {list(GRADES)}")
        return v

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str) -> str:
        # Checked against the school's list in the route, which knows the school.
        if not v.strip() or len(v) > 200:
            raise ValueError("Choose a subject.")
        return v

    @field_validator("chapter")
    @classmethod
    def _chapter(cls, v: Optional[str]) -> Optional[str]:
        # Invisible characters dropped, as in every chapter name: test
        # generation matches chapters exactly, so "Ch 1" plus a zero-width
        # space was never picked (QA 2026-12-17).
        v = clean_text(v or "").strip() or None
        if v is not None and len(v) > 200:
            raise ValueError("chapter must be at most 200 characters")
        return v


@router.patch("/old-tests/{paper_id}")
async def update_old_test_paper(
    paper_id: int,
    payload: OldTestPaperDetails,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    """Set a paper's grade, subject and chapter by hand — for papers the AI
    couldn't classify, or classified wrongly."""
    result = await db.execute(
        select(OldTestPaper).where(
            OldTestPaper.id == paper_id,
            OldTestPaper.teacher_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="Not found.")
    # Fixing the chapter of a paper in a since-removed subject still works.
    if (payload.grade, payload.subject) != (record.grade, record.subject):
        payload.subject = await require_subject(
            db, current_user.school_id, payload.grade, payload.subject)
    record.grade = payload.grade
    record.subject = payload.subject
    record.chapter = payload.chapter
    await db.commit()
    return _paper_dict(record)


def _paper_dict(r: OldTestPaper) -> dict:
    return {
        "id": r.id,
        "original_filename": r.original_filename,
        "grade": r.grade,
        "subject": r.subject,
        "chapter": r.chapter,
        "title": r.title,
        "ai_summary": r.ai_summary,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# CHAPTER DOCUMENTS
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/chapters/upload")
async def upload_chapter_document(
    file: UploadFile = File(...),
    grade: int = Form(...),
    subject: str = Form(...),
    chapter_name: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    """Upload a chapter PDF/image for a specific grade, subject, and chapter."""
    subject, chapter_name = await _checked_scope(
        db, current_user.school_id, grade, subject, chapter_name)
    reject_if_oversize(file, _MAX_DOC_BYTES)
    data = await file.read()
    _enforce_size(file, data)
    # Identify from the bytes. This used to take the extension straight
    # off the filename and hand it to the AI scanner, so the caller
    # chose how their upload was parsed.
    ext = validate_document(data, file.filename or "", _ALLOWED_DOC_EXTS)

    key = f"chapters/{current_user.id}/{uuid.uuid4()}.{ext}"
    try:
        await storage_service.upload_file(BUCKET, key, data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"MinIO upload failed: {e}")
        raise HTTPException(status_code=500, detail="File storage failed.")

    record = ChapterDocument(
        teacher_id=current_user.id,
        file_key=key,
        original_filename=_stored_filename(file.filename),
        grade=grade,
        subject=subject,
        chapter_name=chapter_name,
        school_id=current_user.school_id,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return _chapter_dict(record)


@router.get("/chapters/names")
async def list_chapter_names(
    grade: int,
    subject: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    """
    Return a deduplicated, sorted list of chapter names for a grade+subject.
    Combines chapters from uploaded ChapterDocuments and SyllabusEntry.
    Each item includes whether a PDF has been uploaded for it.
    """
    # Chapters with uploaded PDFs
    q = select(ChapterDocument.chapter_name).where(
        ChapterDocument.teacher_id == current_user.id,
        ChapterDocument.grade == grade,
        ChapterDocument.subject == subject,
    ).distinct()
    result = await db.execute(q)
    pdf_chapters = {row[0] for row in result.all()}

    # Chapters from syllabus (scope reference)
    syl_q = select(SyllabusEntry).where(
        SyllabusEntry.teacher_id == current_user.id,
        SyllabusEntry.grade == grade,
        SyllabusEntry.subject == subject,
    ).limit(1)
    syl_res = await db.execute(syl_q)
    syl = syl_res.scalar_one_or_none()
    syllabus_chapters = set(syl.chapters or []) if syl else set()

    # Merge and annotate
    # One entry per chapter however it was typed: "Polynomials" in the
    # syllabus and an upload named "polynomials " were listed as two chapters,
    # one of them without its file (QA 2026-12-21). Generation already matches
    # names this way (core/chapter_match.py). The syllabus spelling wins.
    def norm(name: str) -> str:
        return " ".join(name.split()).lower()

    with_pdf = {norm(n) for n in pdf_chapters}
    names: dict[str, str] = {}
    for name in sorted(pdf_chapters):
        names.setdefault(norm(name), name)
    for name in sorted(syllabus_chapters):
        names[norm(name)] = name
    return sorted([
        {"name": name, "has_pdf": key in with_pdf}
        for key, name in names.items() if key
    ], key=lambda x: x["name"].lower())


@router.get("/chapters")
async def list_chapter_documents(
    grade: Optional[int] = None,
    subject: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    q = select(ChapterDocument).where(ChapterDocument.teacher_id == current_user.id)
    if grade is not None:
        q = q.where(ChapterDocument.grade == grade)
    if subject:
        q = q.where(ChapterDocument.subject == subject)
    q = q.order_by(ChapterDocument.created_at.desc())
    result = await db.execute(q)
    return [_chapter_dict(r) for r in result.scalars().all()]


@router.delete("/chapters/{chapter_id}", status_code=204)
async def delete_chapter_document(
    chapter_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    result = await db.execute(
        select(ChapterDocument).where(
            ChapterDocument.id == chapter_id,
            ChapterDocument.teacher_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="Not found.")
    try:
        await storage_service.delete_file(BUCKET, record.file_key)
    except Exception:
        pass
    await db.delete(record)
    await db.commit()


def _chapter_dict(r: ChapterDocument) -> dict:
    return {
        "id": r.id,
        "original_filename": r.original_filename,
        "grade": r.grade,
        "subject": r.subject,
        "chapter_name": r.chapter_name,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# SYLLABUS
# ═══════════════════════════════════════════════════════════════════════════════

SYLLABUS_UNREAD = (
    "No chapter list could be read from that file, so your syllabus wasn't "
    "changed. Check it's the syllabus for this grade and subject, or try "
    "again in a few minutes."
)


@router.post("/syllabus/upload")
async def upload_syllabus(
    file: UploadFile = File(...),
    grade: int = Form(...),
    subject: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    """
    Upload a syllabus PDF. AI scans it to extract the chapter list for
    the given grade+subject, then stores both the file and extracted chapters.
    """
    subject, _ = await _checked_scope(db, current_user.school_id, grade, subject)
    reject_if_oversize(file, _MAX_DOC_BYTES)
    data = await file.read()
    _enforce_size(file, data)
    # Identify from the bytes. This used to take the extension straight
    # off the filename and hand it to the AI scanner, so the caller
    # chose how their upload was parsed.
    ext = validate_document(data, file.filename or "", _ALLOWED_DOC_EXTS)

    # Store file in MinIO
    key = f"syllabus/{current_user.id}/{uuid.uuid4()}.{ext}"
    try:
        await storage_service.upload_file(BUCKET, key, data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"MinIO upload failed: {e}")
        raise HTTPException(status_code=500, detail="File storage failed.")

    # Release the DB connection while Claude works (minutes): the pool would
    # otherwise run dry with a few AI jobs at once. Nothing is pending here.
    await db.commit()
    # AI extracts chapter list
    try:
        chapter_list = await ai_service.scan_syllabus(data, ext, grade, subject)
    except Exception as e:
        logger.warning(f"Syllabus AI scan failed: {e}")
        chapter_list = []
    # An empty scan (Claude down, or a file with no chapter list) used to
    # replace the teacher's working syllabus with an empty one, and the app
    # said the chapters were extracted (QA 2026-12-21). Keep the old one.
    if not chapter_list:
        try:
            await storage_service.delete_file(BUCKET, key)
        except Exception:
            logger.warning("Unread syllabus file not removed from storage: %s", key)
        raise HTTPException(status_code=422, detail=SYLLABUS_UNREAD)

    # Upsert: delete old entries for same grade+subject, then insert new.
    # Taken after the AI scan, so the lock is short. Two uploads at once both
    # inserted (QA 2026-12-12) and the next upload then failed on two rows;
    # the teacher's row lock makes them take turns (migration 047 adds the rule).
    await db.execute(
        select(User.id).where(User.id == current_user.id).with_for_update()
    )
    existing = await db.execute(
        select(SyllabusEntry).where(
            SyllabusEntry.teacher_id == current_user.id,
            SyllabusEntry.grade == grade,
            SyllabusEntry.subject == subject,
        )
    )
    # The replaced files go only once the new row is saved: deleted first, a
    # failed save left the old row pointing at a file that was gone.
    replaced_keys = []
    for old in existing.scalars().all():
        if old.file_key:
            replaced_keys.append(old.file_key)
        await db.delete(old)
    await db.flush()  # the old row goes before the new one meets the unique rule

    record = SyllabusEntry(
        teacher_id=current_user.id,
        grade=grade,
        subject=subject,
        chapters=chapter_list,
        file_key=key,
        original_filename=_stored_filename(file.filename or "syllabus"),
        school_id=current_user.school_id,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    for old_key in replaced_keys:
        try:
            await storage_service.delete_file(BUCKET, old_key)
        except Exception:
            logger.warning("Replaced syllabus file not removed from storage: %s", old_key)
    return _syllabus_dict(record)


@router.get("/syllabus")
async def list_syllabus(
    grade: Optional[int] = None,
    subject: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    q = select(SyllabusEntry).where(SyllabusEntry.teacher_id == current_user.id)
    if grade is not None:
        q = q.where(SyllabusEntry.grade == grade)
    if subject:
        q = q.where(SyllabusEntry.subject == subject)
    q = q.order_by(SyllabusEntry.grade, SyllabusEntry.subject)
    result = await db.execute(q)
    return [_syllabus_dict(r) for r in result.scalars().all()]


@router.delete("/syllabus/{syllabus_id}", status_code=204)
async def delete_syllabus(
    syllabus_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_teacher),
):
    result = await db.execute(
        select(SyllabusEntry).where(
            SyllabusEntry.id == syllabus_id,
            SyllabusEntry.teacher_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="Not found.")
    file_key = record.file_key
    await db.delete(record)
    await db.commit()
    # The file went with the row only on replace; a plain delete left it in
    # storage (QA 2026-12-12). Each upload has its own key, so nothing shares it.
    if file_key:
        try:
            await storage_service.delete_file(BUCKET, file_key)
        except Exception:
            logger.warning("Syllabus file not removed from storage: %s", file_key)


def _syllabus_dict(r: SyllabusEntry) -> dict:
    return {
        "id": r.id,
        "grade": r.grade,
        "subject": r.subject,
        "chapters": r.chapters or [],
        "original_filename": r.original_filename,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }
