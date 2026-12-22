"""
Auto-presentation HTTP endpoints.

  POST   /api/presentations/upload                 — teacher uploads chapter PDF
  GET    /api/presentations/                       — school-wide list (one card per teacher_progress)
  GET    /api/presentations/{id}                   — full deck + progress + logs
  POST   /api/presentations/{id}/adopt             — current teacher joins this deck
  PATCH  /api/presentations/{id}/slides/{slide_id} — any teacher edits a slide
  POST   /api/presentations/{id}/period-log        — log a period taught
  PATCH  /api/presentations/{id}/period-log/{log_id}— edit a log (no new quiz)
  DELETE /api/presentations/{id}                   — admin deletes (a teacher: only their failed one)

All endpoints require teacher or admin role. Visibility is school-wide so any
teacher can read any presentation; only the period-log writer's own progress
row is mutated by their period log.
"""

import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import (
    APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response,
    UploadFile, status,
)
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cpu_pool import run_cpu
from app.services.school_branding import school_board
from app.services.deck_pptx import build_deck_pptx, deck_file_name
from app.core.downloads import attachment
from app.models.school import School
from app.core.paper_shuffle import mark_option_order
from app.core.push_recipients import can_receive_push
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.redis_client import redis_manager
from app.core.security import get_current_user
from app.core.academic_year import since, year_started_at
from app.core.grade_guard import require_grade_offered
from app.core.school_subjects import require_subject
from app.core.text_clean import clean_text
from app.core.chapter_decks import (
    chapter_key, decks_of_chapter, is_finished, pick_deck, replace_older_decks,
    require_free_chapter, teaching_now,
)
from app.services.presentation_service import (
    delete_uploaded_source as _delete_uploaded_source,
)
from app.core.upload_scope import checked_chapter
from app.core.upload_utils import (
    reject_if_oversize,
    reject_if_zip_bomb,
    validate_document,
)
from app.models.academic_year import AcademicYear
from app.models.database_models import ChapterDocument
from app.models.presentation import (
    ChapterPresentation,
    PresentationPeriodLog,
    PresentationSlide,
    PresentationStatus,
    PresentationTeacherProgress,
)
from app.models.test import Test, TestType
from app.models.user import StudentProfile, User, UserRole
from app.schemas.test import TestGenerationParams
from app.services.realtime_service import (
    publish_to_grade, publish_to_users, school_staff_ids,
)
from app.schemas.presentation import (
    AvailableChapter,
    ExistingPresentation,
    FromChapterRequest,
    LibraryPresentation,
    PresentationCreateResponse,
    PresentationDetail,
    PresentationListItem,
    PresentationPeriodLogCreate,
    PresentationPeriodLogOut,
    PresentationPeriodLogPatch,
    PresentationProgressOut,
    PresentationSlideOut,
    PresentationSlidePatch,
)
from app.services import (
    ai_service, notification_service, presentation_service, pptx_service,
    storage_service,
)

logger = logging.getLogger(__name__)

router = APIRouter()


_VALID_GRADES = (8, 9, 10)
_MAX_PDF_BYTES = 25 * 1024 * 1024  # 25 MB — chapter PDFs are usually < 5 MB
# Uploaded .pptx decks carry images/media so they run larger than chapter PDFs.
_MAX_DECK_BYTES = 50 * 1024 * 1024  # 50 MB
# Teacher-uploaded decks are paced at a fixed 8 slides per teaching period;
# recommended_periods is then ceil(total_slides / 8).
_UPLOADED_SLIDES_PER_PERIOD = 8

# ── Auto-quiz (period-log → online test) tuning ───────────────────────────────
# Auto-quizzes target 5 MCQs — a single taught period rarely has enough slide
# content to reliably yield a full 10, so 5 keeps generation succeeding.
# (Manually-generated tests are unaffected and can be any length.)
_AUTO_TEST_MCQ_COUNT = 5
from app.core.quiz_window import AUTO_TEST_WINDOW_HOURS as _AUTO_TEST_WINDOW_HOURS
from app.core.test_timing import auto_quiz_time_limit_minutes as _auto_test_time_limit
# Need at least this much slide text to bother asking the AI for a quiz.
_AUTO_TEST_MIN_SOURCE_CHARS = 200


def _require_teacher_or_admin(user: User) -> None:
    if user.role not in (UserRole.teacher, UserRole.admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers and admins can use auto-presentations.",
        )


# Slide/quiz generation is the only paid-AI path in this router. Cap it
# per-user so an accidental or abusive burst can't run up Claude costs —
# nginx's general 120 r/m limit is far too loose for a paid endpoint.
_AI_GEN_MAX_PER_HOUR = 20


async def _enforce_ai_generation_quota(user: User) -> None:
    key = f"rate_limit:ai_gen:{user.id}"
    if await redis_manager.rate_limit(
        key, max_attempts=_AI_GEN_MAX_PER_HOUR, window_seconds=3600
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Generation limit reached ({_AI_GEN_MAX_PER_HOUR}/hour). "
                "Please try again later."
            ),
        )


async def _run_generation_job(presentation_id: int) -> None:
    """Background task wrapper that opens its own DB session."""
    async with AsyncSessionLocal() as db:
        try:
            await presentation_service.run_generation(db, presentation_id)
        except Exception:
            logger.exception("Background generation crashed for id=%s",
                             presentation_id)


async def _notify_teacher(db: AsyncSession, teacher_id: int,
                          title: str, body: str,
                          route: str = "/teacher/presentations") -> None:
    """Best-effort push to a single teacher (auto-quiz ready / failed)."""
    token = (await db.execute(
        select(User.fcm_token).where(User.id == teacher_id, can_receive_push())
    )).scalar_one_or_none()
    if token:
        try:
            await notification_service.send_to_token(
                token=token, title=title, body=body,
                data={"route": route},
            )
        except Exception:
            logger.warning("Auto-quiz teacher notification failed", exc_info=True)




async def _broadcast_auto_quiz_status(db: AsyncSession, test: Test) -> None:
    """Tell the school's staff that an auto-quiz row appeared or changed state.

    The teacher's Tests tab renders the placeholder as "Generating…"; this is
    what flips it to ready/failed (and what makes it show up at all) without
    the teacher pulling to refresh.
    """
    await publish_to_users(
        await school_staff_ids(db, school_id=test.school_id),
        {
            "event": "auto_quiz_status",
            "test_id": test.id,
            "status": test.generation_status,
            "title": test.title,
            "grade": test.grade,
            "test_type": "online",
        },
    )


async def _announce_presentation_change(
    db: AsyncSession, school_id: int, presentation_id: int, change: str,
) -> None:
    """Tell the school's staff that a deck, or somebody's progress through it,
    changed.

    The library and the dashboard's progress cards are school-wide, so every
    teacher's screen is showing this deck. Without the event they keep the old
    picture until someone pulls to refresh.
    """
    await publish_to_users(
        await school_staff_ids(db, school_id=school_id),
        {
            "event": "presentation_updated",
            "presentation_id": presentation_id,
            "change": change,
        },
    )


async def _run_auto_test_job(
    test_id: int, presentation_id: int, teacher_id: int,
    slides_from: int, slides_to: int,
) -> None:
    """Fill in the auto-quiz placeholder for the slides a teacher just logged.

    `create_period_log` creates the Test row up front in `generating` state so
    the teacher's Tests tab shows progress immediately. This job sources the
    covered slides' text (title + body + speaker notes), asks the AI for a
    10-MCQ quiz, and on success fills the row in and publishes it (7-minute
    timer, 48-hour window) so it reflects to students and parents. If a clean
    10-MCQ quiz can't be produced, the row is flipped to `failed` and the
    teacher is notified — the row stays visible so the teacher knows what
    happened.
    """
    async with AsyncSessionLocal() as db:
        async def _mark_failed(title: str, body: str, log_msg: str) -> None:
            logger.info(log_msg)
            # Store the human-readable reason on the row so the teacher sees it
            # in-app on the failed card — a push notification isn't reliable
            # (web/Safari rarely delivers FCM).
            await db.execute(
                update(Test).where(Test.id == test_id).values(
                    generation_status="failed", is_published=False,
                    generation_error=body,
                )
            )
            await db.commit()
            failed = (await db.execute(
                select(Test).where(Test.id == test_id)
            )).scalar_one_or_none()
            if failed is not None:
                await _broadcast_auto_quiz_status(db, failed)
            await _notify_teacher(db, teacher_id, title, body,
                                  route="/teacher/tests")

        try:
            # The placeholder may have been deleted by the teacher before the
            # job ran — if so there's nothing to fill in.
            test = (await db.execute(
                select(Test).where(Test.id == test_id)
            )).scalar_one_or_none()
            if test is None:
                logger.info("Auto-quiz placeholder %s gone before job ran", test_id)
                return

            pres = (await db.execute(
                select(ChapterPresentation).where(
                    ChapterPresentation.id == presentation_id
                )
            )).scalar_one_or_none()
            if pres is None:
                await _mark_failed(
                    "Quiz not created",
                    "The presentation this quiz was based on no longer exists.",
                    f"Auto-quiz pres={presentation_id} gone for test={test_id}",
                )
                return

            # Covered slides are [slides_from, slides_to) — slides_to is the new
            # current position (exclusive).
            slides = (await db.execute(
                select(PresentationSlide).where(
                    PresentationSlide.presentation_id == presentation_id,
                    PresentationSlide.slide_index >= slides_from,
                    PresentationSlide.slide_index < slides_to,
                ).order_by(PresentationSlide.slide_index)
            )).scalars().all()

            parts: List[str] = []
            for s in slides:
                block = s.title.strip()
                if s.body_md.strip():
                    block += "\n" + s.body_md.strip()
                if s.speaker_notes.strip():
                    block += "\n" + s.speaker_notes.strip()
                parts.append(block)
            chapter_text = "\n\n".join(p for p in parts if p)

            if len(chapter_text) < _AUTO_TEST_MIN_SOURCE_CHARS:
                await _mark_failed(
                    "Quiz not created",
                    f"Not enough slide content to build a quiz for "
                    f"'{pres.chapter_name}' (slides {slides_from + 1}-{slides_to}).",
                    f"Auto-quiz failed (thin source: {len(chapter_text)} chars) "
                    f"for pres={presentation_id} slides {slides_from}-{slides_to}",
                )
                return

            params = TestGenerationParams(
                title=f"Auto Quiz — {pres.chapter_name}",
                grade=pres.grade,
                subject=pres.subject,
                chapter=pres.chapter_name,
                test_type=TestType.online,
                mcq_count=_AUTO_TEST_MCQ_COUNT,
                fill_blank_count=0,
                true_false_count=0,
                match_following_count=0,
                vsa_count=0,
                short_answer_count=0,
                long_answer_count=0,
                diagram_count=0,
                include_numericals=False,
                time_limit_minutes=_auto_test_time_limit(_AUTO_TEST_MCQ_COUNT),
                board=await school_board(db, pres.school_id),
            )

            # Release the DB connection while Claude works (minutes): the pool would
            # otherwise run dry with a few AI jobs at once. Nothing is pending here.
            await db.commit()
            try:
                questions = await ai_service.generate_mcqs_from_text(
                    chapter_text, params
                )
            except Exception:
                logger.exception("Auto-quiz AI generation failed for pres=%s",
                                 presentation_id)
                await _mark_failed(
                    "Quiz not created",
                    f"Couldn't auto-generate a quiz for '{pres.chapter_name}' "
                    f"(slides {slides_from + 1}-{slides_to}). Try again or make "
                    f"one manually.",
                    f"Auto-quiz AI error for test={test_id}",
                )
                return

            # Keep only well-formed 4-option MCQs and require a full set of 10.
            mcqs = [
                q for q in questions
                if q.get("type") == "mcq"
                and isinstance(q.get("options"), dict)
                and len(q["options"]) >= 2
                and str(q.get("answer", "")).strip()
            ][:_AUTO_TEST_MCQ_COUNT]

            if len(mcqs) < _AUTO_TEST_MCQ_COUNT:
                await _mark_failed(
                    "Quiz not created",
                    f"Couldn't build a full {_AUTO_TEST_MCQ_COUNT}-question quiz "
                    f"for '{pres.chapter_name}' (slides {slides_from + 1}-"
                    f"{slides_to}). The covered portion may be too short.",
                    f"Auto-quiz failed (only {len(mcqs)}/{_AUTO_TEST_MCQ_COUNT} "
                    f"MCQs) for test={test_id}",
                )
                return

            for i, q in enumerate(mcqs, start=1):
                q["id"] = i
                q["marks"] = 1

            now = datetime.now(timezone.utc)
            await db.execute(
                update(Test).where(Test.id == test_id).values(
                    questions=mark_option_order(mcqs),
                    total_marks=float(len(mcqs)),
                    # Recompute from the actual count: slides may yield fewer
                    # questions than the target, and the time must match.
                    time_limit_minutes=_auto_test_time_limit(len(mcqs)),
                    # Left unpublished on purpose. Nothing else in this chain has
                    # a human in it — a teacher uploads a PDF, a model writes the
                    # slides, and those become questions — so this is the only
                    # point at which someone reads the AI's output before children
                    # see it. Manual tests already work this way; auto-quizzes used
                    # to publish themselves and skip the same gate.
                    is_published=False,
                    generation_status="ready",
                    generation_error=None,
                    # No deadline yet. The 48-hour window starts when the teacher
                    # publishes (see _start_window_on_first_publish), so review
                    # time comes out of the teacher's day, not the students'.
                    expires_at=None,
                )
            )
            await db.commit()

            # Deliberately no _broadcast_new_test here: students cannot open an
            # unpublished test, and telling them one exists would only produce a
            # notification that leads nowhere. The broadcast happens on publish.
            await _notify_teacher(
                db, teacher_id, "Quiz ready to review",
                f"Your auto-quiz for '{pres.chapter_name}' (slides "
                f"{slides_from + 1}-{slides_to}) is ready — {len(mcqs)} questions. "
                f"Check the questions, then publish it. Students can't see it "
                f"until you do; they then get {_AUTO_TEST_WINDOW_HOURS} hours.",
                route="/teacher/tests",
            )
            logger.info("Auto-quiz generated, awaiting teacher publish: "
                        "test=%s pres=%s slides %s-%s",
                        test_id, presentation_id, slides_from, slides_to)
        except Exception:
            logger.exception("Auto-quiz job crashed for test=%s", test_id)
            try:
                await db.execute(
                    update(Test).where(Test.id == test_id).values(
                        generation_status="failed", is_published=False,
                    )
                )
                await db.commit()
            except Exception:
                logger.exception("Failed to mark auto-quiz %s failed", test_id)


# ── POST /upload ─────────────────────────────────────────────────────────────


@router.post("/upload", response_model=PresentationCreateResponse,
             status_code=status.HTTP_202_ACCEPTED)
async def upload_chapter(
    background_tasks: BackgroundTasks,
    grade: int = Form(...),
    subject: str = Form(...),
    chapter_name: str = Form(...),
    replace: bool = Form(False),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PresentationCreateResponse:
    """Upload a chapter PDF. Returns immediately with status=PROCESSING.
    Claude analysis + slide generation runs in the background; the client
    can poll GET /{id} or listen for the `presentation_ready` WebSocket
    event."""
    _require_teacher_or_admin(current_user)
    if current_user.school_id is not None:
        await require_grade_offered(db, current_user.school_id, grade)

    if grade not in _VALID_GRADES:
        raise HTTPException(status_code=422, detail="Grade must be 8, 9, or 10.")
    # Before the file is read, the quota charged or anything stored (see
    # app/core/upload_scope.py). Column limits: subject 100, chapter 300.
    subject = await require_subject(db, current_user.school_id, grade, subject)
    chapter_name = checked_chapter(chapter_name, 300)
    await require_free_chapter(
        db, current_user.school_id, grade, subject, chapter_name, replace)

    # Reject by declared size before buffering the whole PDF into memory; the
    # post-read length check below stays as the source of truth.
    reject_if_oversize(file, _MAX_PDF_BYTES)
    data = await file.read()
    if len(data) > _MAX_PDF_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"PDF too large (max {_MAX_PDF_BYTES // (1024 * 1024)} MB).",
        )

    # Decide the type from the bytes. This previously trusted `content_type` or
    # the filename extension, both of which the client sets — so anything at all
    # could be stored as a .pdf and handed to the AI pipeline. Also covers the
    # empty-body case (422).
    validate_document(data, file.filename or "", {"pdf"})
    # Charged only once the file is usable: a refused upload (locked, empty,
    # not a PDF) used to spend one of the teacher's hourly generations.
    await _enforce_ai_generation_quota(current_user)

    # A second tap on Upload made, and paid for, the same deck twice (QA
    # 2026-12-19): the same PDF for the same chapter within a minute.
    sent_key = "deck:" + hashlib.sha256(repr((
        current_user.id, grade, subject, chapter_name,
        hashlib.sha256(data).hexdigest())).encode()).hexdigest()[:32]
    if not await redis_manager.consume_idempotency_key(sent_key, ttl_seconds=60):
        raise HTTPException(
            status_code=409,
            detail="That chapter was just uploaded. Its slides are being made.")

    # Store the PDF in object storage. Key includes a uuid so re-uploads of
    # the same chapter never collide.
    pdf_key = f"presentations/{current_user.id}/{uuid.uuid4().hex}.pdf"
    bucket = settings.MINIO_BUCKET_PDFS
    try:
        await storage_service.upload_file(bucket, pdf_key, data, "application/pdf")
    except HTTPException:
        await redis_manager.release_idempotency_key(sent_key)
        raise
    except Exception as exc:
        logger.exception("Storage upload failed for presentation source PDF.")
        await redis_manager.release_idempotency_key(sent_key)
        raise HTTPException(status_code=502, detail="Storage upload failed.") from exc

    row = ChapterPresentation(
        created_by_teacher_id=current_user.id,
        grade=grade,
        subject=subject,
        chapter_name=chapter_name,
        source_pdf_key=f"{bucket}/{pdf_key}",
        status=PresentationStatus.PROCESSING,
        school_id=current_user.school_id,
    )
    db.add(row)
    await db.commit()
    # Note: no PresentationTeacherProgress row is created here. The uploader
    # has to explicitly hit POST /{id}/adopt (the "Adopt for my class"
    # button) to put the deck on their dashboard. Uploading just adds it
    # to the school-wide library.

    background_tasks.add_task(_run_generation_job, row.id)

    return PresentationCreateResponse(
        presentation_id=row.id, status=row.status.value
    )


# ── POST /upload-deck ────────────────────────────────────────────────────────


@router.post("/upload-deck", response_model=PresentationCreateResponse,
             status_code=status.HTTP_201_CREATED)
async def upload_deck(
    grade: int = Form(...),
    subject: str = Form(...),
    chapter_name: str = Form(...),
    replace: bool = Form(False),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PresentationCreateResponse:
    """Upload an existing PowerPoint (.pptx) deck to teach as-is.

    Unlike /upload (chapter PDF → Claude writes the slides), this reads the
    slides the teacher already authored and stores them verbatim — no AI, so
    it returns status=READY synchronously. The deck is paced at a fixed 8
    slides per period and recommended_periods is computed as
    ceil(total_slides / 8). Google Slides are supported by downloading them as
    PowerPoint (.pptx) first.
    """
    _require_teacher_or_admin(current_user)
    if current_user.school_id is not None:
        await require_grade_offered(db, current_user.school_id, grade)

    if grade not in _VALID_GRADES:
        raise HTTPException(status_code=422, detail="Grade must be 8, 9, or 10.")
    # Before the file is read, the quota charged or anything stored (see
    # app/core/upload_scope.py). Column limits: subject 100, chapter 300.
    subject = await require_subject(db, current_user.school_id, grade, subject)
    chapter_name = checked_chapter(chapter_name, 300)
    await require_free_chapter(
        db, current_user.school_id, grade, subject, chapter_name, replace)

    filename = (file.filename or "").lower()
    if filename.endswith(".ppt") and not filename.endswith(".pptx"):
        raise HTTPException(
            status_code=415,
            detail=("Legacy .ppt files aren't supported. Open it in PowerPoint "
                    "or Google Slides and save/download as .pptx."),
        )
    _PPTX_CONTENT_TYPES = (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/octet-stream",
        "application/zip",
        "",
    )
    if (file.content_type or "") not in _PPTX_CONTENT_TYPES \
            and not filename.endswith(".pptx"):
        raise HTTPException(
            status_code=415,
            detail="Only PowerPoint (.pptx) uploads are supported.",
        )

    reject_if_oversize(file, _MAX_DECK_BYTES)
    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="Uploaded file is empty.")
    if len(data) > _MAX_DECK_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Deck too large (max {_MAX_DECK_BYTES // (1024 * 1024)} MB).",
        )
    # .pptx is a ZIP/OOXML container — guard against a mislabelled upload.
    if data[:4] != b"PK\x03\x04":
        raise HTTPException(
            status_code=415,
            detail=("That doesn't look like a .pptx file. In Google Slides use "
                    "File → Download → Microsoft PowerPoint (.pptx)."),
        )

    # The 50 MB cap above bounds the *upload*, not what it unpacks to. A ZIP can
    # reach ~1000:1 on repetitive data, so a deck that passed every check so far
    # can still expand to tens of gigabytes and exhaust memory the moment
    # python-pptx opens it. This reads the archive's declared sizes only — no
    # entry is decompressed — and must run before parse_pptx, which is the step
    # that would blow up.
    reject_if_zip_bomb(data)

    # Parse first so a bad deck fails fast without leaving an orphan upload.
    try:
        slides_payload = await run_cpu(pptx_service.parse_pptx, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Store the original deck (informational / for re-download); failure here
    # is non-fatal to the parse but we surface it like the PDF path does.
    deck_key = f"presentations/{current_user.id}/{uuid.uuid4().hex}.pptx"
    bucket = settings.MINIO_BUCKET_PDFS
    try:
        await storage_service.upload_file(
            bucket, deck_key, data,
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Storage upload failed for uploaded presentation deck.")
        raise HTTPException(status_code=502, detail="Storage upload failed.") from exc

    total_slides = len(slides_payload)
    periods = pptx_service.recommended_periods(
        total_slides, _UPLOADED_SLIDES_PER_PERIOD
    )

    row = ChapterPresentation(
        created_by_teacher_id=current_user.id,
        grade=grade,
        subject=subject,
        chapter_name=chapter_name,
        source_pdf_key=f"{bucket}/{deck_key}",
        total_slides=total_slides,
        recommended_periods=periods,
        default_slides_per_period=_UPLOADED_SLIDES_PER_PERIOD,
        status=PresentationStatus.READY,
        school_id=current_user.school_id,
    )
    db.add(row)
    await db.flush()  # assign row.id before adding slides

    for i, s in enumerate(slides_payload):
        db.add(PresentationSlide(
            presentation_id=row.id,
            slide_index=i,
            title=s["title"],
            body_md=s["body_md"],
            speaker_notes=s["speaker_notes"],
            school_id=current_user.school_id,
        ))
    await db.flush()
    old_files = await replace_older_decks(db, row)
    await db.commit()
    for old_key in old_files:
        await _delete_uploaded_source(db, old_key)
    # Like /upload, no auto-adoption — the teacher hits "Adopt for my class"
    # to put it on their dashboard.

    await _announce_presentation_change(
        db, current_user.school_id, row.id, "added")

    return PresentationCreateResponse(
        presentation_id=row.id, status=row.status.value
    )


# ── GET /available-chapters ──────────────────────────────────────────────────


@router.get("/available-chapters", response_model=List[AvailableChapter])
async def list_available_chapters(
    grade: Optional[int] = None,
    subject: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[AvailableChapter]:
    """List every chapter PDF in the school-wide database, plus a flag for
    whether an auto-presentation has already been generated for it. The
    intended UX is to pick a row and click "Generate" (or "Open existing")
    rather than re-uploading the same chapter PDF.

    Note: /teacher/database/chapters filters by current teacher; this view
    is intentionally school-wide so any teacher can pick any chapter doc.
    """
    _require_teacher_or_admin(current_user)

    q = select(ChapterDocument).where(
        ChapterDocument.school_id == current_user.school_id
    )
    if grade is not None:
        q = q.where(ChapterDocument.grade == grade)
    if subject:
        q = q.where(ChapterDocument.subject == subject)
    q = q.order_by(
        ChapterDocument.subject, ChapterDocument.grade,
        ChapterDocument.created_at.desc(),
    )
    chapters = (await db.execute(q)).scalars().all()

    # The school's decks, matched by chapter name as well as by PDF: two
    # teachers' copies of one chapter share its presentation.
    dq = select(ChapterPresentation).where(
        ChapterPresentation.school_id == current_user.school_id)
    if grade is not None:
        dq = dq.where(ChapterPresentation.grade == grade)
    if subject:
        dq = dq.where(func.lower(ChapterPresentation.subject) == subject.strip().lower())
    decks = (await db.execute(dq)).scalars().all()

    def _key(row):
        return row.grade, row.subject.strip().lower(), chapter_key(row.chapter_name)

    by_name: dict = {}
    by_document: dict = {}
    for d in decks:
        by_name.setdefault(_key(d), []).append(d)
        if d.source_chapter_document_id is not None:
            by_document.setdefault(d.source_chapter_document_id, []).append(d)

    info = await _existing_info(db, current_user.school_id, decks)
    username_map = await _usernames(db, {c.teacher_id for c in chapters})

    rows: List[AvailableChapter] = []
    shown: set = set()
    for c in chapters:
        its_decks = by_name.get(_key(c), []) + by_document.get(c.id, [])
        shown.update(d.id for d in its_decks)
        deck = pick_deck(its_decks)
        rows.append(AvailableChapter(
            chapter_document_id=c.id,
            teacher_id=c.teacher_id,
            teacher_username=username_map.get(c.teacher_id, "?"),
            grade=c.grade,
            subject=c.subject,
            chapter_name=c.chapter_name,
            original_filename=c.original_filename,
            created_at=c.created_at,
            existing_presentation_id=deck.id if deck else None,
            existing_presentation_status=deck.status.value if deck else None,
            existing=info[deck.id] if deck else None,
        ))
    # Decks made from an upload, or whose chapter PDF was deleted since.
    for same in by_name.values():
        deck = pick_deck(same)
        if deck.id in shown or deck.status == PresentationStatus.FAILED:
            continue
        rows.append(AvailableChapter(
            grade=deck.grade, subject=deck.subject, chapter_name=deck.chapter_name,
            created_at=deck.created_at, existing_presentation_id=deck.id,
            existing_presentation_status=deck.status.value, existing=info[deck.id],
        ))
    rows.sort(key=lambda x: (x.subject, x.grade))  # stable: newest first within
    return rows


_FORMER_TEACHER = "a former teacher"


async def _usernames(db: AsyncSession, ids: set) -> dict:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return {uid: name for uid, name in (await db.execute(
        select(User.id, User.username).where(User.id.in_(ids)))).all()}


async def _existing_info(db: AsyncSession, school_id: int, decks) -> dict:
    names = await _usernames(db, {d.created_by_teacher_id for d in decks})
    using = await teaching_now(db, school_id, decks)
    return {d.id: ExistingPresentation(
        presentation_id=d.id, status=d.status.value, grade=d.grade,
        subject=d.subject, chapter_name=d.chapter_name, total_slides=d.total_slides,
        created_by_username=names.get(d.created_by_teacher_id, _FORMER_TEACHER),
        created_at=d.created_at, teaching_count=len(using.get(d.id, ())),
    ) for d in decks}


# ── GET /existing ────────────────────────────────────────────────────────────


@router.get("/existing", response_model=Optional[ExistingPresentation])
async def existing_presentation(
    grade: int,
    subject: str,
    chapter_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Optional[ExistingPresentation]:
    """The presentation this chapter already has, or null. The app asks before
    an upload, so the teacher can use it instead of paying for a new one."""
    _require_teacher_or_admin(current_user)
    deck = pick_deck([d for d in await decks_of_chapter(
        db, current_user.school_id, grade, subject, clean_text(chapter_name))
        if d.status != PresentationStatus.FAILED])
    if deck is None:
        return None
    return (await _existing_info(db, current_user.school_id, [deck]))[deck.id]


# ── POST /from-chapter ───────────────────────────────────────────────────────


@router.post("/from-chapter", response_model=PresentationCreateResponse,
             status_code=status.HTTP_201_CREATED)
async def create_from_chapter(
    payload: FromChapterRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PresentationCreateResponse:
    """Find-or-create a presentation for an existing chapter document.

    If a presentation already exists for the chapter doc, just adopt it
    (create the caller's teacher_progress row) and return its id. If not,
    create a new ChapterPresentation pointing at the chapter doc's
    file_key and kick off Claude generation in the background. Either
    way, the caller ends up with a teacher_progress row pointing at the
    deck.
    """
    _require_teacher_or_admin(current_user)

    chapter = (await db.execute(
        select(ChapterDocument).where(
            ChapterDocument.id == payload.chapter_document_id,
            ChapterDocument.school_id == current_user.school_id,
        ).with_for_update()  # two taps must not pay for two decks
    )).scalar_one_or_none()
    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter document not found.")

    chapter_name = ((payload.chapter_name_override or "").strip()
                    or chapter.chapter_name.strip())
    # Find-or-create the shared presentation row. A failed deck made from some
    # other file isn't retried here; the new deck clears it when it is ready.
    existing = pick_deck([d for d in await decks_of_chapter(
        db, current_user.school_id, chapter.grade, chapter.subject,
        chapter_name, chapter.id, lock=True)
        if d.status != PresentationStatus.FAILED
        or d.source_chapter_document_id == chapter.id])

    if existing is not None and existing.status == PresentationStatus.FAILED:
        # A failed (or interrupted, see app/core/stuck_jobs.py) deck would
        # otherwise block this chapter for good: generate it again in place,
        # so anyone who already adopted it gets the finished deck.
        await _enforce_ai_generation_quota(current_user)
        deck_id = existing.id
        claimed = await db.execute(
            update(ChapterPresentation).where(
                ChapterPresentation.id == deck_id,
                ChapterPresentation.status == PresentationStatus.FAILED,
            ).values(status=PresentationStatus.PROCESSING, failure_reason=None)
        )
        if claimed.rowcount:
            # Start clean: no half-saved slides from the failed run.
            await db.execute(delete(PresentationSlide).where(
                PresentationSlide.presentation_id == deck_id))
        await db.commit()
        if claimed.rowcount:
            background_tasks.add_task(_run_generation_job, deck_id)
        return PresentationCreateResponse(
            presentation_id=deck_id, status=PresentationStatus.PROCESSING.value
        )

    if existing is not None and not (
            payload.replace and existing.status == PresentationStatus.READY):
        # Idempotent — return the deck someone already generated for this
        # chapter doc. No auto-adopt: caller still has to POST /adopt to
        # put it on their dashboard.
        return PresentationCreateResponse(
            presentation_id=existing.id, status=existing.status.value
        )

    # No existing deck, or the teacher asked for a new one → this path kicks off a paid Claude generation, so
    # enforce the per-user quota here (cache-hit adoptions above are free and
    # intentionally not counted).
    await _enforce_ai_generation_quota(current_user)

    # Create fresh. Reuse the chapter doc's file_key directly — no copy.
    row = ChapterPresentation(
        created_by_teacher_id=current_user.id,
        grade=chapter.grade,
        subject=chapter.subject,
        chapter_name=chapter_name,
        source_pdf_key=f"{settings.MINIO_BUCKET_DATABASE}/{chapter.file_key}",
        source_chapter_document_id=chapter.id,
        status=PresentationStatus.PROCESSING,
        school_id=current_user.school_id,
    )
    db.add(row)
    await db.commit()
    # Same as /upload — no auto-progress row. Caller must explicitly adopt.

    background_tasks.add_task(_run_generation_job, row.id)
    return PresentationCreateResponse(
        presentation_id=row.id, status=row.status.value
    )


# ── GET /library ─────────────────────────────────────────────────────────────


@router.get("/library", response_model=List[LibraryPresentation])
async def list_library(
    grade: Optional[int] = None,
    subject: Optional[str] = None,
    include_processing: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[LibraryPresentation]:
    """School-wide presentation library — one row per presentation (NOT per
    teacher-progress). Used by the "Presentations" tab in the teacher
    Database screen so any teacher can browse + adopt a deck someone else
    already generated.

    By default only includes READY decks; pass include_processing=true to
    also surface ones still being generated.
    """
    _require_teacher_or_admin(current_user)

    q = select(ChapterPresentation).where(
        ChapterPresentation.school_id == current_user.school_id
    )
    if not include_processing:
        q = q.where(ChapterPresentation.status == PresentationStatus.READY)
    if grade is not None:
        q = q.where(ChapterPresentation.grade == grade)
    if subject:
        q = q.where(ChapterPresentation.subject == subject)
    q = q.order_by(
        ChapterPresentation.subject,
        ChapterPresentation.grade,
        ChapterPresentation.created_at.desc(),
    )
    presentations = (await db.execute(q)).scalars().all()
    if not presentations:
        return []

    pres_ids = [p.id for p in presentations]
    creator_ids = {p.created_by_teacher_id for p in presentations}

    # Bulk fetch progress rows for all of these presentations in one round
    # trip — used to count adopters, count who's completed, and look up
    # the caller's own progress.
    full_progress_rows = (await db.execute(
        select(PresentationTeacherProgress)
        .where(PresentationTeacherProgress.presentation_id.in_(pres_ids),
               # A deck is reused every year; last year's classes don't count.
               since(PresentationTeacherProgress.updated_at,
                     await year_started_at(db, current_user.school_id)))
    )).scalars().all()
    adopters_by_pres: dict[int, set[int]] = {}
    completed_by_pres: dict[int, set[int]] = {}
    last_completion_by_pres: dict[int, datetime] = {}
    my_progress_by_pres: dict[int, PresentationTeacherProgress] = {}
    # Need quick lookup of presentation meta to decide "completed"
    pres_by_id = {p.id: p for p in presentations}
    for pr in full_progress_rows:
        adopters_by_pres.setdefault(pr.presentation_id, set()).add(pr.teacher_id)
        pres = pres_by_id.get(pr.presentation_id)
        if pres is not None:
            if is_finished(pr, pres):
                completed_by_pres.setdefault(pr.presentation_id, set()).add(
                    pr.teacher_id
                )
                # Track the most recent completion timestamp for sorting.
                prev = last_completion_by_pres.get(pr.presentation_id)
                if prev is None or pr.updated_at > prev:
                    last_completion_by_pres[pr.presentation_id] = pr.updated_at
        if pr.teacher_id == current_user.id:
            my_progress_by_pres[pr.presentation_id] = pr

    username_map = await _usernames(db, creator_ids)

    def _lifecycle(p: ChapterPresentation) -> str:
        """Per-caller state — describes the current teacher's relationship
        to this deck, not the school-wide aggregate. This is what drives the
        Pending / On going / Completed grouping in the library tab."""
        if current_user.id in completed_by_pres.get(p.id, set()):
            return "COMPLETED"
        if current_user.id in adopters_by_pres.get(p.id, set()):
            return "ONGOING"
        return "PENDING"

    return [
        LibraryPresentation(
            presentation_id=p.id,
            grade=p.grade,
            subject=p.subject,
            chapter_name=p.chapter_name,
            status=p.status.value,
            total_slides=p.total_slides,
            recommended_periods=p.recommended_periods,
            default_slides_per_period=p.default_slides_per_period,
            created_by_username=username_map.get(p.created_by_teacher_id, _FORMER_TEACHER),
            created_at=p.created_at,
            adopter_count=len(adopters_by_pres.get(p.id, set())),
            completed_count=len(completed_by_pres.get(p.id, set())),
            already_adopted_by_me=(
                current_user.id in adopters_by_pres.get(p.id, set())
            ),
            my_is_completed=(
                current_user.id in completed_by_pres.get(p.id, set())
            ),
            last_completion_at=last_completion_by_pres.get(p.id),
            lifecycle_state=_lifecycle(p),
            can_delete=_can_delete(current_user, p),
        )
        for p in presentations
    ]


# ── GET / (list) ─────────────────────────────────────────────────────────────


async def in_progress_presentation_items(
    db: AsyncSession,
    *,
    school_id: int,
    grade: Optional[int] = None,
) -> List[PresentationListItem]:
    """In-progress READY decks for a school, optionally narrowed to one grade.

    Shared by the teacher/admin school-wide dashboard list and the grade-scoped
    student/parent dashboards (one card per teacher_progress row, so the same
    chapter taught by three teachers shows three). A deck drops out once the
    teacher has finished it (slides or periods). `grade=None` keeps the whole
    school; a grade value narrows it to that class, which is how a student/parent
    sees only their own grade's chapters.
    """
    from sqlalchemy import or_

    conditions = [
        ChapterPresentation.school_id == school_id,
        ChapterPresentation.status == PresentationStatus.READY,
        or_(
            ChapterPresentation.total_slides == 0,
            PresentationTeacherProgress.current_slide_index
                < ChapterPresentation.total_slides,
        ),
        or_(
            ChapterPresentation.recommended_periods == 0,
            PresentationTeacherProgress.periods_used
                < ChapterPresentation.recommended_periods,
        ),
    ]
    if grade is not None:
        conditions.append(ChapterPresentation.grade == grade)

    # Progress rows have no academic year and Close Year leaves them in place,
    # so without this a new class saw last year's half-taught chapter — often
    # credited to a teacher who has since been removed (#31). Count only
    # progress touched since the current year started, by a teacher who still
    # exists.
    year_started = (await db.execute(
        select(AcademicYear.started_at).where(
            AcademicYear.school_id == school_id,
            AcademicYear.is_current == True,
        )
    )).scalar_one_or_none()
    if year_started is not None:
        conditions.append(PresentationTeacherProgress.updated_at >= year_started)

    rows = (await db.execute(
        select(ChapterPresentation, PresentationTeacherProgress)
        .join(
            PresentationTeacherProgress,
            PresentationTeacherProgress.presentation_id == ChapterPresentation.id,
        )
        .join(User, User.id == PresentationTeacherProgress.teacher_id)
        .where(*conditions, User.deleted_at.is_(None), User.is_active.is_(True))
        .order_by(PresentationTeacherProgress.updated_at.desc())
    )).all()

    # Bulk-fetch usernames for both creator + per-row teacher to avoid N+1.
    user_ids: set[int] = set()
    for pres, prog in rows:
        user_ids.add(pres.created_by_teacher_id)
        user_ids.add(prog.teacher_id)
    user_map: dict[int, str] = {}
    if user_ids:
        usernames = (await db.execute(
            select(User.id, User.username).where(User.id.in_(user_ids))
        )).all()
        user_map = {uid: uname for uid, uname in usernames}

    items: List[PresentationListItem] = []
    for pres, prog in rows:
        items.append(PresentationListItem(
            presentation_id=pres.id,
            grade=pres.grade,
            subject=pres.subject,
            chapter_name=pres.chapter_name,
            status=pres.status.value,
            total_slides=pres.total_slides,
            recommended_periods=pres.recommended_periods,
            default_slides_per_period=pres.default_slides_per_period,
            created_by_teacher_id=pres.created_by_teacher_id,
            created_by_username=user_map.get(pres.created_by_teacher_id, _FORMER_TEACHER),
            created_at=pres.created_at,
            teacher_id=prog.teacher_id,
            teacher_username=user_map.get(prog.teacher_id, "?"),
            current_slide_index=prog.current_slide_index,
            periods_used=prog.periods_used,
        ))
    return items


@router.get("/", response_model=List[PresentationListItem])
async def list_presentations(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[PresentationListItem]:
    """School-wide dashboard list — IN-PROGRESS decks only. One card per
    (teacher_progress) row so the same chapter taught by three teachers
    shows three cards.

    A deck disappears from the dashboard once the teacher has finished it
    (slides_covered >= total_slides OR periods_used >= recommended_periods),
    but it stays in the library tab as "completed". Only READY presentations
    are shown — PROCESSING and FAILED rows live exclusively in the library.
    """
    _require_teacher_or_admin(current_user)
    return await in_progress_presentation_items(
        db, school_id=current_user.school_id
    )


# ── GET /{id} ────────────────────────────────────────────────────────────────


@router.get("/{presentation_id}", response_model=PresentationDetail)
async def get_presentation(
    presentation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PresentationDetail:
    _require_teacher_or_admin(current_user)

    pres = (await db.execute(
        select(ChapterPresentation).where(ChapterPresentation.id == presentation_id, ChapterPresentation.school_id == current_user.school_id)
    )).scalar_one_or_none()
    if pres is None:
        raise HTTPException(status_code=404, detail="Presentation not found.")

    slides = (await db.execute(
        select(PresentationSlide)
        .where(PresentationSlide.presentation_id == presentation_id)
        .order_by(PresentationSlide.slide_index)
    )).scalars().all()

    # Reused every year: show this year's classes, not last year's.
    year_started = await year_started_at(db, current_user.school_id)
    progress_rows = (await db.execute(
        select(PresentationTeacherProgress)
        .where(PresentationTeacherProgress.presentation_id == presentation_id,
               since(PresentationTeacherProgress.updated_at, year_started))
    )).scalars().all()

    period_logs = (await db.execute(
        select(PresentationPeriodLog)
        .where(PresentationPeriodLog.presentation_id == presentation_id,
               since(PresentationPeriodLog.created_at, year_started))
        .order_by(PresentationPeriodLog.period_date.desc(),
                  PresentationPeriodLog.created_at.desc())
    )).scalars().all()

    # Bulk-fetch usernames for everyone involved.
    user_ids: set[int] = {pres.created_by_teacher_id}
    if pres.last_edited_by:
        user_ids.add(pres.last_edited_by)
    for s in slides:
        if s.last_edited_by:
            user_ids.add(s.last_edited_by)
    for p in progress_rows:
        user_ids.add(p.teacher_id)
    for log in period_logs:
        user_ids.add(log.teacher_id)
    user_map: dict[int, str] = {}
    if user_ids:
        rows = (await db.execute(
            select(User.id, User.username).where(User.id.in_(user_ids))
        )).all()
        user_map = {uid: uname for uid, uname in rows}

    # Look up — but do NOT create — the caller's progress row. Adoption is
    # explicit via POST /{id}/adopt or via the "Adopt for my class" button
    # in the library tab. Viewing the deck no longer puts it on the
    # caller's dashboard.
    me_progress = next(
        (p for p in progress_rows if p.teacher_id == current_user.id),
        None,
    )
    my_adopted = me_progress is not None

    if me_progress is not None:
        remaining = presentation_service.estimate_remaining(
            me_progress, pres.total_slides, pres.recommended_periods
        )
    else:
        remaining = {
            "slides_left": pres.total_slides,
            "periods_left": pres.recommended_periods,
            "slides_per_period_suggested": pres.default_slides_per_period,
        }

    return PresentationDetail(
        id=pres.id,
        grade=pres.grade,
        subject=pres.subject,
        chapter_name=pres.chapter_name,
        status=pres.status.value,
        failure_reason=pres.failure_reason,
        total_slides=pres.total_slides,
        recommended_periods=pres.recommended_periods,
        default_slides_per_period=pres.default_slides_per_period,
        created_by_teacher_id=pres.created_by_teacher_id,
        created_by_username=user_map.get(pres.created_by_teacher_id, _FORMER_TEACHER),
        created_at=pres.created_at,
        last_edited_by_username=(
            user_map.get(pres.last_edited_by) if pres.last_edited_by else None
        ),
        last_edited_at=pres.last_edited_at,
        slides=[
            PresentationSlideOut(
                id=s.id, slide_index=s.slide_index, title=s.title,
                body_md=s.body_md, speaker_notes=s.speaker_notes,
                last_edited_by_username=(
                    user_map.get(s.last_edited_by) if s.last_edited_by else None
                ),
                last_edited_at=s.last_edited_at,
            )
            for s in slides
        ],
        all_progress=[
            PresentationProgressOut(
                teacher_id=p.teacher_id,
                teacher_username=user_map.get(p.teacher_id, "?"),
                current_slide_index=p.current_slide_index,
                periods_used=p.periods_used,
                updated_at=p.updated_at,
            )
            for p in progress_rows
        ],
        period_logs=[
            PresentationPeriodLogOut(
                id=log.id, teacher_id=log.teacher_id,
                teacher_username=user_map.get(log.teacher_id, "?"),
                period_date=log.period_date,
                period_number=log.period_number,
                slides_covered_from=log.slides_covered_from,
                slides_covered_to=log.slides_covered_to,
                notes=log.notes, created_at=log.created_at,
            )
            for log in period_logs
        ],
        my_adopted=my_adopted,
        can_delete=_can_delete(current_user, pres),
        my_current_slide_index=(
            me_progress.current_slide_index if me_progress else 0
        ),
        my_periods_used=(me_progress.periods_used if me_progress else 0),
        my_slides_left=remaining["slides_left"],
        my_periods_left=remaining["periods_left"],
        my_slides_per_period_suggested=remaining["slides_per_period_suggested"],
    )


# ── GET /{id}/pptx ───────────────────────────────────────────────────────────

_PPTX_TYPE = ("application/vnd.openxmlformats-officedocument."
              "presentationml.presentation")


@router.get("/{presentation_id}/pptx")
async def download_presentation_pptx(
    presentation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """The deck as a PowerPoint file in the slides skill's look, each box
    flying in on a click. Anyone who can open the deck can download it."""
    _require_teacher_or_admin(current_user)
    pres = (await db.execute(
        select(ChapterPresentation).where(
            ChapterPresentation.id == presentation_id,
            ChapterPresentation.school_id == current_user.school_id)
    )).scalar_one_or_none()
    if pres is None:
        raise HTTPException(status_code=404, detail="Presentation not found.")
    if pres.status != PresentationStatus.READY:
        raise HTTPException(
            status_code=409,
            detail="This presentation isn't ready yet. Try again when it has finished.")
    slides = (await db.execute(
        select(PresentationSlide)
        .where(PresentationSlide.presentation_id == presentation_id)
        .order_by(PresentationSlide.slide_index)
    )).scalars().all()
    if not slides:
        raise HTTPException(status_code=409, detail="This presentation has no slides.")
    school_name = (await db.execute(
        select(School.name).where(School.id == pres.school_id))).scalar_one_or_none()
    data = await run_cpu(
        build_deck_pptx,
        [{"title": s.title, "body_md": s.body_md, "speaker_notes": s.speaker_notes}
         for s in slides],
        grade=pres.grade, subject=pres.subject, chapter=pres.chapter_name,
        school_name=school_name,
    )
    return Response(
        content=data, media_type=_PPTX_TYPE,
        headers={"Content-Disposition": attachment(
            deck_file_name(pres.grade, pres.chapter_name))},
    )


# ── POST /{id}/adopt ─────────────────────────────────────────────────────────


@router.post("/{presentation_id}/adopt",
             status_code=status.HTTP_201_CREATED)
async def adopt_presentation(
    presentation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Create the current teacher's progress row for this presentation.
    Idempotent: re-calls just return the existing row's id."""
    _require_teacher_or_admin(current_user)

    pres = (await db.execute(
        select(ChapterPresentation.id).where(
            ChapterPresentation.id == presentation_id,
            ChapterPresentation.school_id == current_user.school_id,
        )
    )).scalar_one_or_none()
    if pres is None:
        raise HTTPException(status_code=404, detail="Presentation not found.")

    progress = await presentation_service.get_or_create_progress(
        db, presentation_id, current_user.id
    )
    await db.commit()
    await _announce_presentation_change(
        db, current_user.school_id, presentation_id, "adopted")
    return {
        "progress_id": progress.id,
        "presentation_id": presentation_id,
        "teacher_id": current_user.id,
        "current_slide_index": progress.current_slide_index,
    }


# ── DELETE /{id}/adopt ───────────────────────────────────────────────────────


@router.delete("/{presentation_id}/adopt",
               status_code=status.HTTP_204_NO_CONTENT)
async def unadopt_presentation(
    presentation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Remove the current teacher's deck from their dashboard.

    Deletes the caller's progress row plus their own period logs for this
    presentation, so the card disappears from the dashboard and a later
    re-adoption starts fresh. The shared deck, its slides, other teachers'
    progress, and any auto-quizzes already published to students are left
    untouched. Idempotent: 404 only if the caller never adopted it.
    """
    _require_teacher_or_admin(current_user)

    progress = (await db.execute(
        select(PresentationTeacherProgress).where(
            PresentationTeacherProgress.presentation_id == presentation_id,
            PresentationTeacherProgress.teacher_id == current_user.id,
        )
    )).scalar_one_or_none()
    if progress is None:
        raise HTTPException(
            status_code=404,
            detail="You haven't adopted this presentation.",
        )

    # Drop this teacher's own period logs so a re-adoption starts clean.
    await db.execute(
        delete(PresentationPeriodLog).where(
            PresentationPeriodLog.presentation_id == presentation_id,
            PresentationPeriodLog.teacher_id == current_user.id,
        )
    )
    await db.delete(progress)
    await db.commit()
    await _announce_presentation_change(
        db, current_user.school_id, presentation_id, "unadopted")


# ── PATCH /{id}/slides/{slide_id} ────────────────────────────────────────────


@router.patch("/{presentation_id}/slides/{slide_id}",
              response_model=PresentationSlideOut)
async def patch_slide(
    presentation_id: int,
    slide_id: int,
    payload: PresentationSlidePatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PresentationSlideOut:
    """Any teacher may edit any slide. Last-write-wins."""
    _require_teacher_or_admin(current_user)

    slide = (await db.execute(
        select(PresentationSlide).where(
            PresentationSlide.id == slide_id,
            PresentationSlide.presentation_id == presentation_id,
            PresentationSlide.school_id == current_user.school_id,
        )
    )).scalar_one_or_none()
    if slide is None:
        raise HTTPException(status_code=404, detail="Slide not found.")

    touched = False
    if payload.title is not None:
        slide.title = payload.title
        touched = True
    if payload.body_md is not None:
        slide.body_md = payload.body_md
        touched = True
    if payload.speaker_notes is not None:
        slide.speaker_notes = payload.speaker_notes
        touched = True

    if not touched:
        raise HTTPException(status_code=422, detail="No editable fields supplied.")

    now = datetime.now(timezone.utc)
    slide.last_edited_by = current_user.id
    slide.last_edited_at = now

    # Mirror onto the parent so the list view shows recent activity.
    pres = (await db.execute(
        select(ChapterPresentation).where(ChapterPresentation.id == presentation_id, ChapterPresentation.school_id == current_user.school_id)
    )).scalar_one_or_none()
    if pres is not None:
        pres.last_edited_by = current_user.id
        pres.last_edited_at = now

    await db.commit()
    await db.refresh(slide)
    await _announce_presentation_change(
        db, current_user.school_id, presentation_id, "slide_edited")

    return PresentationSlideOut(
        id=slide.id, slide_index=slide.slide_index, title=slide.title,
        body_md=slide.body_md, speaker_notes=slide.speaker_notes,
        last_edited_by_username=current_user.username,
        last_edited_at=slide.last_edited_at,
    )


# ── POST /{id}/period-log ────────────────────────────────────────────────────


@router.post("/{presentation_id}/period-log",
             response_model=PresentationPeriodLogOut,
             status_code=status.HTTP_201_CREATED)
async def create_period_log(
    presentation_id: int,
    payload: PresentationPeriodLogCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PresentationPeriodLogOut:
    """Log a period taught. Updates the current teacher's progress row to
    point at `slides_covered_to` (clamped to total_slides) and bumps
    periods_used.

    Side effect: schedules an auto-generated 10-MCQ online quiz covering the
    slides taught this period (7-minute timer, 48-hour window) so students
    get tested on exactly the portion just completed."""
    _require_teacher_or_admin(current_user)

    pres = (await db.execute(
        select(ChapterPresentation).where(ChapterPresentation.id == presentation_id, ChapterPresentation.school_id == current_user.school_id)
    )).scalar_one_or_none()
    if pres is None:
        raise HTTPException(status_code=404, detail="Presentation not found.")
    if pres.status != PresentationStatus.READY:
        raise HTTPException(
            status_code=409,
            detail="Presentation is not ready yet — wait for generation to finish.",
        )

    # Period logs require an explicit adoption — the dashboard progress
    # bar only exists after the teacher hits POST /adopt. We don't auto-
    # create here because that would put the deck on the teacher's
    # dashboard via a side-channel.
    #
    # Locked until the log, the progress and the quiz placeholder are saved: a
    # double tap read the same position twice and made two logs, two quizzes
    # and one counted period.
    progress = (await db.execute(
        select(PresentationTeacherProgress).where(
            PresentationTeacherProgress.presentation_id == presentation_id,
            PresentationTeacherProgress.teacher_id == current_user.id,
        ).with_for_update()
    )).scalar_one_or_none()
    if progress is None or presentation_service.is_last_years(
            progress, await year_started_at(db, current_user.school_id)):
        raise HTTPException(
            status_code=409,
            detail=(
                "Adopt this presentation first (\"Adopt for my class\") "
                "before logging a period."
            ),
        )
    if payload.slides_covered_to < progress.current_slide_index:
        raise HTTPException(
            status_code=422,
            detail=(
                f"slides_covered_to ({payload.slides_covered_to}) cannot be less "
                f"than your current position ({progress.current_slide_index})."
            ),
        )
    to_idx = min(payload.slides_covered_to, pres.total_slides)
    # The same log again (a double tap, or the app's retry after a lost
    # response) would otherwise count a second period.
    if not await redis_manager.consume_idempotency_key(
        f"period-log:{current_user.id}:{presentation_id}:"
        f"{payload.period_date}:{payload.period_number}:{to_idx}",
        ttl_seconds=60,
    ):
        raise HTTPException(status_code=409, detail="That period was just logged.")

    slides_from = progress.current_slide_index
    log = PresentationPeriodLog(
        presentation_id=presentation_id,
        teacher_id=current_user.id,
        period_date=payload.period_date,
        period_number=payload.period_number,
        slides_covered_from=slides_from,
        slides_covered_to=to_idx,
        notes=(payload.notes or "").strip() or None,
        school_id=current_user.school_id,
    )
    db.add(log)

    progress.current_slide_index = to_idx
    progress.periods_used += 1
    await db.flush()

    placeholder = None
    # Auto-quiz the portion just taught (no-op if no new slides were covered).
    # The Test row is created here, synchronously, in a `generating` state so
    # the teacher's Tests tab shows progress immediately; the background job
    # fills it in (→ ready/published) or flips it to `failed`.
    if to_idx > slides_from:
        # Don't quiz a range twice in a year. Decks outlive Close Year, so last
        # year's quiz must not cost this year's class theirs.
        already = (await db.execute(
            select(Test.id).where(
                Test.presentation_id == presentation_id,
                Test.auto_generated == True,   # noqa: E712
                Test.slides_from == slides_from,
                Test.slides_to == to_idx,
                since(Test.created_at,
                      await year_started_at(db, current_user.school_id)),
            ).limit(1)
        )).scalar_one_or_none()
        if already is None:
            placeholder = Test(
                title=f"Auto Quiz — {pres.chapter_name} (slides "
                      f"{slides_from + 1}-{to_idx})",
                teacher_id=current_user.id,
                grade=pres.grade,
                subject=pres.subject,
                test_type=TestType.online,
                questions=[],
                total_marks=0.0,
                time_limit_minutes=_auto_test_time_limit(_AUTO_TEST_MCQ_COUNT),
                is_published=False,
                auto_generated=True,
                generation_status="generating",
                presentation_id=presentation_id,
                slides_from=slides_from,
                slides_to=to_idx,
                school_id=current_user.school_id,
            )
            db.add(placeholder)
    await db.commit()
    await db.refresh(log)
    if placeholder is not None:
        await db.refresh(placeholder)
        # Push the placeholder to every teacher's Tests list right away —
        # otherwise it only appears on a manual refresh, and the polling
        # that tracks generating → ready never starts because the list the
        # screen is showing has no generating row in it.
        await _broadcast_auto_quiz_status(db, placeholder)
        background_tasks.add_task(
            _run_auto_test_job,
            placeholder.id, presentation_id, current_user.id,
            slides_from, to_idx,
        )

    await _announce_presentation_change(
        db, current_user.school_id, presentation_id, "period_logged")

    return PresentationPeriodLogOut(
        id=log.id,
        teacher_id=log.teacher_id,
        teacher_username=current_user.username,
        period_date=log.period_date,
        period_number=log.period_number,
        slides_covered_from=log.slides_covered_from,
        slides_covered_to=log.slides_covered_to,
        notes=log.notes,
        created_at=log.created_at,
    )


# ── PATCH /{id}/period-log/{log_id} ──────────────────────────────────────────


@router.patch("/{presentation_id}/period-log/{log_id}",
              response_model=PresentationPeriodLogOut)
async def update_period_log(
    presentation_id: int,
    log_id: int,
    payload: PresentationPeriodLogPatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PresentationPeriodLogOut:
    """Edit a previously-logged period (date / period number / slides covered /
    notes).

    Unlike creating a log, editing NEVER schedules an auto-quiz — it only
    corrects the record. The author's progress pointer is recomputed from
    their logs so the dashboard stays consistent, but `periods_used` is left
    untouched (an edit is not a new period). Any quiz already generated for
    this period is left as-is."""
    _require_teacher_or_admin(current_user)

    log = (await db.execute(
        select(PresentationPeriodLog).where(
            PresentationPeriodLog.id == log_id,
            PresentationPeriodLog.presentation_id == presentation_id,
            PresentationPeriodLog.school_id == current_user.school_id,
        )
    )).scalar_one_or_none()
    if log is None:
        raise HTTPException(status_code=404, detail="Period log not found.")
    if (current_user.role != UserRole.admin
            and log.teacher_id != current_user.id):
        raise HTTPException(
            status_code=403,
            detail="You can only edit period logs you created.",
        )

    pres = (await db.execute(
        select(ChapterPresentation).where(
            ChapterPresentation.id == presentation_id)
    )).scalar_one_or_none()
    if pres is None:
        raise HTTPException(status_code=404, detail="Presentation not found.")

    if payload.period_date is not None:
        log.period_date = payload.period_date
    if payload.period_number is not None:
        log.period_number = payload.period_number
    if payload.notes is not None:
        log.notes = payload.notes.strip() or None
    if payload.slides_covered_to is not None:
        to_idx = min(payload.slides_covered_to, pres.total_slides)
        if to_idx < log.slides_covered_from:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"slides_covered_to ({to_idx}) cannot be less than where "
                    f"this period started (slide {log.slides_covered_from})."
                ),
            )
        log.slides_covered_to = to_idx

    await db.commit()
    await db.refresh(log)

    # Keep the author's progress pointer in sync with their furthest-covered
    # slide across all their logs. periods_used is intentionally unchanged.
    progress = (await db.execute(
        select(PresentationTeacherProgress).where(
            PresentationTeacherProgress.presentation_id == presentation_id,
            PresentationTeacherProgress.teacher_id == log.teacher_id,
        )
    )).scalar_one_or_none()
    if progress is not None:
        furthest = (await db.execute(
            select(func.max(PresentationPeriodLog.slides_covered_to)).where(
                PresentationPeriodLog.presentation_id == presentation_id,
                PresentationPeriodLog.teacher_id == log.teacher_id,
            )
        )).scalar_one()
        progress.current_slide_index = furthest or 0
        await db.commit()

    author_username = (await db.execute(
        select(User.username).where(User.id == log.teacher_id)
    )).scalar_one_or_none() or "?"

    await _announce_presentation_change(
        db, current_user.school_id, presentation_id, "period_log_edited")

    return PresentationPeriodLogOut(
        id=log.id,
        teacher_id=log.teacher_id,
        teacher_username=author_username,
        period_date=log.period_date,
        period_number=log.period_number,
        slides_covered_from=log.slides_covered_from,
        slides_covered_to=log.slides_covered_to,
        notes=log.notes,
        created_at=log.created_at,
    )


# ── POST /auto-quiz/{test_id}/retry ──────────────────────────────────────────


@router.post("/auto-quiz/{test_id}/retry",
             status_code=status.HTTP_202_ACCEPTED)
async def retry_auto_quiz(
    test_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Re-run generation for a failed auto-quiz, reusing its original slide
    range. Flips the row back to `generating`; the Tests tab picks the change
    up via its normal polling."""
    _require_teacher_or_admin(current_user)

    test = (await db.execute(
        select(Test).where(
            Test.id == test_id,
            Test.school_id == current_user.school_id,
        )
    )).scalar_one_or_none()
    if test is None or not test.auto_generated:
        raise HTTPException(status_code=404, detail="Auto-quiz not found.")
    if current_user.role != UserRole.admin and test.teacher_id != current_user.id:
        raise HTTPException(
            status_code=403, detail="You can only retry quizzes you created.",
        )
    if test.generation_status != "failed":
        raise HTTPException(
            status_code=409, detail="Only a failed quiz can be retried.",
        )
    if (test.presentation_id is None or test.slides_from is None
            or test.slides_to is None):
        raise HTTPException(
            status_code=409,
            detail="This quiz is missing its source slides and can't be retried.",
        )

    # Retry is a fresh paid-AI call — hold it to the same per-teacher quota.
    await _enforce_ai_generation_quota(current_user)

    # Only one of several retries sent at once gets to start the job.
    claimed = await db.execute(
        update(Test).where(
            Test.id == test_id, Test.generation_status == "failed",
        ).values(generation_status="generating", generation_error=None)
    )
    await db.commit()
    if claimed.rowcount == 0:
        raise HTTPException(
            status_code=409, detail="Only a failed quiz can be retried.",
        )

    background_tasks.add_task(
        _run_auto_test_job,
        test.id, test.presentation_id, test.teacher_id,
        test.slides_from, test.slides_to,
    )
    return {"status": "generating"}


def _can_delete(user: User, pres: ChapterPresentation) -> bool:
    return user.role == UserRole.admin or (
        pres.status == PresentationStatus.FAILED
        and pres.created_by_teacher_id == user.id)


# ── DELETE /{id} ─────────────────────────────────────────────────────────────


@router.delete("/{presentation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_presentation(
    presentation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Presentations are kept for every year's classes, so only an admin
    deletes one. A teacher can still clear away their own failed attempt."""
    _require_teacher_or_admin(current_user)

    pres = (await db.execute(
        select(ChapterPresentation).where(ChapterPresentation.id == presentation_id, ChapterPresentation.school_id == current_user.school_id)
    )).scalar_one_or_none()
    if pres is None:
        raise HTTPException(status_code=404, detail="Presentation not found.")
    if not _can_delete(current_user, pres):
        raise HTTPException(
            status_code=403,
            detail="Presentations are kept for every year. Ask your admin to delete this one.",
        )

    source_key = pres.source_pdf_key
    await db.delete(pres)
    await db.commit()
    await _delete_uploaded_source(db, source_key)
    await _announce_presentation_change(
        db, current_user.school_id, presentation_id, "deleted")
