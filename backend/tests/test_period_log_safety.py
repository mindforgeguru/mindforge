"""Logging a period: double taps, dates, next year's quiz, interrupted jobs."""
import inspect
from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.core.school_time import school_today
from app.routers import presentations as p
from app.schemas.presentation import PresentationPeriodLogCreate, PresentationPeriodLogPatch


@pytest.mark.parametrize("days, ok", [(0, True), (1, True), (-30, True), (2, False), (-400, False)])
def test_period_date_window(days, ok):
    d = school_today() + timedelta(days=days)
    for make in (lambda: PresentationPeriodLogCreate(period_date=d, slides_covered_to=1),
                 lambda: PresentationPeriodLogPatch(period_date=d)):
        if ok:
            assert make().period_date == d
        else:
            with pytest.raises(ValidationError):
                make()


def test_one_transaction_under_the_lock():
    src = inspect.getsource(p.create_period_log)
    assert "with_for_update()" in src
    assert "consume_idempotency_key(" in src
    # Committing before the quiz check released the lock.
    assert src.count("db.commit()") == 1
    assert src.index("placeholder = Test(") < src.index("db.commit()")


def test_quiz_dedupe_is_this_year_and_tolerates_duplicates():
    src = inspect.getsource(p.create_period_log)
    assert "year_started_at(" in src and ".limit(1)" in src


def test_retry_claims_the_row():
    assert "claimed.rowcount == 0" in inspect.getsource(p.retry_auto_quiz)


def test_deck_creation_locks_the_chapter():
    assert "with_for_update()" in inspect.getsource(p.create_from_chapter)


@pytest.mark.asyncio
async def test_sweep_fails_only_the_jobs_unfinished_at_startup(monkeypatch):
    # A retry reuses its row, so "created before startup" failed a retry
    # started just after a restart; the sweep now goes by the ids it saw.
    from app.core import stuck_jobs
    seen = []

    async def no_sleep(_):
        pass

    async def at_startup(engine):
        return [3], [9]

    async def fake(engine, quiz_ids, deck_ids):
        seen.append((quiz_ids, deck_ids))
        return 0

    monkeypatch.setattr(stuck_jobs.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(stuck_jobs, "unfinished_ids", at_startup)
    monkeypatch.setattr(stuck_jobs, "fail_unfinished", fake)
    await stuck_jobs.sweep_after_startup(None)
    assert seen == [([3], [9])]


@pytest.mark.asyncio
async def test_sweep_does_nothing_when_nothing_was_unfinished(monkeypatch):
    from app.core import stuck_jobs
    slept = []

    async def sleep(s):
        slept.append(s)

    async def none(engine):
        return [], []

    monkeypatch.setattr(stuck_jobs.asyncio, "sleep", sleep)
    monkeypatch.setattr(stuck_jobs, "unfinished_ids", none)
    await stuck_jobs.sweep_after_startup(None)
    assert slept == []


def test_failure_reason_hides_internals():
    from app.services.presentation_service import _friendly_failure_reason as reason
    raw = ("S3 operation failed; code: NoSuchKey, resource: /mindforge-database/x.pdf, "
           "request_id: 18ED6AB2ED400")
    assert "mindforge" not in reason(RuntimeError(raw)) and "upload" in reason(RuntimeError(raw))
    assert "host" not in reason(RuntimeError("connection to host 10.0.0.5 refused"))
    assert reason(ValueError("The chapter is empty.")) == "The chapter is empty."
