"""One lasting presentation per chapter (user decision 2026-12-22).

A chapter's presentation belongs to the school, not to the teacher or the year:
the syllabus hardly changes, and a deck costs AI credits to make. So a teacher
is told about the deck a chapter already has and either uses it or makes a new
one. A new one takes the old one's place only once it is READY: if making it
fails, the old deck is still there.
"""
import re
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.academic_year import since, year_started_at
from app.models.presentation import (
    ChapterPresentation, PresentationStatus, PresentationTeacherProgress,
)

BEING_MADE = "This chapter's presentation is being made right now. Please wait for it to finish."
ALREADY_THERE = ("This chapter already has a presentation. Use it, or choose "
                 "to create a new one, which replaces it.")


def chapter_key(name: Optional[str]) -> str:
    """"  force  and motion" and "Force and Motion" are one chapter."""
    return re.sub(r"\s+", " ", (name or "")).strip().lower()


def same_chapter(school_id: int, grade: int, subject: str, chapter: str,
                 document_id: Optional[int] = None):
    """Decks of this chapter: by name, or made from the same chapter PDF."""
    col = ChapterPresentation.chapter_name
    match = and_(
        ChapterPresentation.grade == grade,
        func.lower(ChapterPresentation.subject) == subject.strip().lower(),
        func.lower(func.trim(func.regexp_replace(col, r"\s+", " ", "g")))
        == chapter_key(chapter),
    )
    if document_id is not None:
        match = or_(match, ChapterPresentation.source_chapter_document_id == document_id)
    return and_(ChapterPresentation.school_id == school_id, match)


def pick_deck(decks):
    """The deck to offer: a finished one, else one being made, else a failed
    one; the newest of each."""
    order = {PresentationStatus.READY: 0, PresentationStatus.PROCESSING: 1}
    return min(decks, key=lambda d: (order.get(d.status, 2), -d.id), default=None)


async def decks_of_chapter(db: AsyncSession, school_id: int, grade: int, subject: str,
                           chapter: str, document_id: Optional[int] = None,
                           *, lock: bool = False) -> list:
    if lock:
        # Held until commit: two teachers must not both pay for one chapter.
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(
            f"deck:{school_id}:{grade}:{subject.strip().lower()}:{chapter_key(chapter)}"))))
    return list((await db.execute(select(ChapterPresentation).where(
        same_chapter(school_id, grade, subject, chapter, document_id)))).scalars())


async def require_free_chapter(db: AsyncSession, school_id: int, grade: int, subject: str,
                               chapter: str, replace: bool) -> None:
    """Refuse a new deck while one is being made, or when one exists and the
    teacher hasn't said to replace it."""
    decks = await decks_of_chapter(db, school_id, grade, subject, chapter, lock=True)
    if any(d.status == PresentationStatus.PROCESSING for d in decks):
        raise HTTPException(status_code=409, detail=BEING_MADE)
    if not replace and any(d.status == PresentationStatus.READY for d in decks):
        raise HTTPException(status_code=409, detail=ALREADY_THERE)


def is_finished(progress, deck) -> bool:
    return bool((deck.total_slides > 0 and progress.current_slide_index >= deck.total_slides)
                or (deck.recommended_periods > 0
                    and progress.periods_used >= deck.recommended_periods))


async def teaching_now(db: AsyncSession, school_id: int, decks) -> dict:
    """{deck id: ids of the teachers part-way through it this school year}."""
    by_id = {d.id: d for d in decks}
    if not by_id:
        return {}
    started = await year_started_at(db, school_id)
    rows = (await db.execute(select(PresentationTeacherProgress).where(
        PresentationTeacherProgress.presentation_id.in_(by_id),
        since(PresentationTeacherProgress.updated_at, started)))).scalars()
    out: dict = {}
    for p in rows:
        if not is_finished(p, by_id[p.presentation_id]):
            out.setdefault(p.presentation_id, set()).add(p.teacher_id)
    return out


async def replace_older_decks(db: AsyncSession, new_deck) -> list:
    """The new deck is READY: remove the chapter's older ones, in the caller's
    transaction. Teachers part-way through an old deck get the new one on their
    dashboard, from its first slide (its slides are different). Returns the old
    decks' stored files, to delete after the commit."""
    older = [d for d in await decks_of_chapter(
        db, new_deck.school_id, new_deck.grade, new_deck.subject,
        new_deck.chapter_name, new_deck.source_chapter_document_id)
        if d.id != new_deck.id and d.status != PresentationStatus.PROCESSING]
    if not older:
        return []
    using = await teaching_now(db, new_deck.school_id, older)
    already = set((await db.execute(select(PresentationTeacherProgress.teacher_id).where(
        PresentationTeacherProgress.presentation_id == new_deck.id))).scalars())
    for teacher_id in set().union(*using.values()) - already:
        db.add(PresentationTeacherProgress(
            presentation_id=new_deck.id, teacher_id=teacher_id,
            current_slide_index=0, periods_used=0, school_id=new_deck.school_id))
    keys = [d.source_pdf_key for d in older if d.source_pdf_key]
    # Slides, progress and period logs go with the deck (ON DELETE CASCADE);
    # quizzes already made from it stay.
    await db.execute(delete(ChapterPresentation).where(
        ChapterPresentation.id.in_([d.id for d in older])))
    return keys
