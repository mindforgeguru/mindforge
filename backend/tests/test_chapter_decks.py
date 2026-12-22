"""One lasting presentation per chapter (user decision 2026-12-22): kept every
year, replaced only on purpose and only once the new one is ready, deleted by
the admin. Everything is faked; no database, storage or Claude."""
import asyncio
import inspect
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest
from fastapi import HTTPException

from app.core import chapter_decks as cd
from app.models.presentation import PresentationStatus as St
from app.models.user import UserRole
from app.routers import presentations as pr
from app.services import presentation_service as ps


def deck(id, status=St.READY, **kw):
    return NS(id=id, status=status, total_slides=10, recommended_periods=2, **kw)


def test_spacing_and_capitals_are_the_same_chapter():
    assert cd.chapter_key("  Force  and Motion ") == cd.chapter_key("force and\tmotion")
    assert cd.chapter_key("Force") != cd.chapter_key("Friction")


def test_the_finished_deck_is_offered_before_a_newer_failed_one():
    assert cd.pick_deck([deck(1), deck(3, St.FAILED), deck(2, St.PROCESSING)]).id == 1
    assert cd.pick_deck([deck(3, St.FAILED), deck(2, St.PROCESSING)]).id == 2
    assert cd.pick_deck([deck(1), deck(4)]).id == 4
    assert cd.pick_deck([]) is None


@pytest.mark.parametrize("statuses, replace, allowed", [
    ([], False, True),
    ([St.FAILED], False, True),
    ([St.READY], False, False),
    ([St.READY], True, True),
    ([St.READY, St.PROCESSING], True, False),
])
def test_a_second_deck_needs_the_teachers_say_so(monkeypatch, statuses, replace, allowed):
    async def found(*a, lock=False, **k):
        assert lock, "two teachers must not both pay for one chapter"
        return [deck(i, s) for i, s in enumerate(statuses)]
    monkeypatch.setattr(cd, "decks_of_chapter", found)
    call = cd.require_free_chapter(None, 1, 8, "Physics", "Force", replace)
    if allowed:
        asyncio.run(call)
    else:
        with pytest.raises(HTTPException) as e:
            asyncio.run(call)
        assert e.value.status_code == 409


def test_uploads_ask_before_the_file_is_read_or_the_quota_charged():
    for fn in (pr.upload_chapter, pr.upload_deck):
        src = inspect.getsource(fn)
        assert src.index("require_free_chapter(") < src.index("await file.read()")


def test_the_old_deck_goes_only_after_the_new_one_is_ready():
    src = inspect.getsource(ps.run_generation)
    assert src.index("PresentationStatus.READY") < src.index("replace_older_decks(")
    assert src.count("replace_older_decks(") == 1
    # Its file goes only once the change is saved.
    tail = src[src.index("replace_older_decks("):]
    assert tail.index("db.commit()") < tail.index("delete_uploaded_source(")


@pytest.mark.parametrize("role, status, mine, allowed", [
    (UserRole.admin, St.READY, False, True),
    (UserRole.teacher, St.READY, True, False),
    (UserRole.teacher, St.PROCESSING, True, False),
    (UserRole.teacher, St.FAILED, True, True),
    (UserRole.teacher, St.FAILED, False, False),
])
def test_only_the_admin_deletes_a_presentation(role, status, mine, allowed):
    row = deck(1, status, created_by_teacher_id=7 if mine else 8)
    assert pr._can_delete(NS(id=7, role=role), row) is allowed


def test_last_years_pace_does_not_count_this_year():
    start = datetime(2026, 4, 1, tzinfo=timezone.utc)
    assert ps.is_last_years(NS(updated_at=start - timedelta(days=1)), start)
    assert not ps.is_last_years(NS(updated_at=start), start)
    assert not ps.is_last_years(NS(updated_at=start), None)
