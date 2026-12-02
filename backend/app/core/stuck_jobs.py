"""Clearing AI jobs that a restart cut short.

Slide decks and auto-quizzes are built by in-process background tasks. A deploy
or crash part-way left the row at "generating"/"PROCESSING" for good: the app
shows a spinner, a quiz can't be retried (only a failed one can), and the
chapter can't get another deck. A while after starting, each worker marks as
failed whatever was already unfinished before it started.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import text

logger = logging.getLogger(__name__)

# Longer than any job takes, so one still running in another worker finishes.
GRACE_SECONDS = 15 * 60
MESSAGE = "Generation was interrupted. Please try again."


async def fail_unfinished(engine, created_before: datetime) -> int:
    async with engine.begin() as conn:
        quizzes = await conn.execute(text(
            "UPDATE tests SET generation_status = 'failed', generation_error = :msg "
            "WHERE generation_status = 'generating' AND created_at < :t"
        ), {"msg": MESSAGE, "t": created_before})
        decks = await conn.execute(text(
            "UPDATE chapter_presentations SET status = 'FAILED', failure_reason = :msg "
            "WHERE status = 'PROCESSING' AND created_at < :t"
        ), {"msg": MESSAGE, "t": created_before})
    return quizzes.rowcount + decks.rowcount


async def sweep_after_startup(engine) -> None:
    started = datetime.now(timezone.utc)
    await asyncio.sleep(GRACE_SECONDS)
    try:
        n = await fail_unfinished(engine, started)
        if n:
            logger.warning("Marked %d interrupted AI job(s) as failed.", n)
    except Exception:
        logger.exception("Interrupted-job sweep failed")
