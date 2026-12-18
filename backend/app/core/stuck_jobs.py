"""Clearing AI jobs that a restart cut short.

Slide decks and auto-quizzes are built by in-process background tasks. A deploy
or crash part-way left the row at "generating"/"PROCESSING" for good: the app
shows a spinner, a quiz can't be retried (only a failed one can), and the
chapter can't get another deck. A while after starting, each worker marks as
failed whatever was already unfinished before it started.
"""
import asyncio
import logging

from sqlalchemy import text

logger = logging.getLogger(__name__)

# Longer than any job takes, so one still running in another worker finishes.
GRACE_SECONDS = 15 * 60
MESSAGE = "Generation was interrupted. Please try again."


async def unfinished_ids(engine) -> tuple[list[int], list[int]]:
    """The quizzes and decks unfinished right now."""
    async with engine.connect() as conn:
        quizzes = (await conn.execute(text(
            "SELECT id FROM tests WHERE generation_status = 'generating'"
        ))).scalars().all()
        decks = (await conn.execute(text(
            "SELECT id FROM chapter_presentations WHERE status = 'PROCESSING'"
        ))).scalars().all()
    return list(quizzes), list(decks)


async def fail_unfinished(engine, quiz_ids: list[int], deck_ids: list[int]) -> int:
    """Fail the given jobs that are still unfinished."""
    n = 0
    async with engine.begin() as conn:
        if quiz_ids:
            n += (await conn.execute(text(
                "UPDATE tests SET generation_status = 'failed', generation_error = :msg "
                "WHERE generation_status = 'generating' AND id = ANY(:ids)"
            ), {"msg": MESSAGE, "ids": quiz_ids})).rowcount
        if deck_ids:
            n += (await conn.execute(text(
                "UPDATE chapter_presentations SET status = 'FAILED', failure_reason = :msg "
                "WHERE status = 'PROCESSING' AND id = ANY(:ids)"
            ), {"msg": MESSAGE, "ids": deck_ids})).rowcount
    return n


async def sweep_after_startup(engine) -> None:
    # The jobs unfinished at startup, by id. It used to fail anything created
    # before startup, but a retry reuses its row (and its old created_at), so
    # a retry started in the 15 minutes after a restart was failed mid-run and
    # could be retried again: a second paid AI call (2026-12-18). A retry only
    # starts from "failed", so a row unfinished at startup isn't one.
    try:
        quiz_ids, deck_ids = await unfinished_ids(engine)
    except Exception:
        logger.exception("Interrupted-job sweep failed")
        return
    if not quiz_ids and not deck_ids:
        return
    await asyncio.sleep(GRACE_SECONDS)
    try:
        n = await fail_unfinished(engine, quiz_ids, deck_ids)
        if n:
            logger.warning("Marked %d interrupted AI job(s) as failed.", n)
    except Exception:
        logger.exception("Interrupted-job sweep failed")
