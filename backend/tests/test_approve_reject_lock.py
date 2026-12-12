"""Approve and reject lock the request row (QA 2026-12-12).

Both at once gave approve a 500, or a 200 for an account the reject then
deleted. With the lock, whichever comes second sees the first one's result.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.routers import admin


def _locked_lookup():
    """A select() stand-in that records whether the query asked for a lock."""
    query = MagicMock()
    query.where.return_value = query
    query.with_for_update.return_value = query
    return MagicMock(return_value=query), query


@pytest.mark.parametrize("call", [
    lambda db, adm: admin.approve_user(5, db, adm),
    lambda db, adm: admin.delete_pending_user(5, db, adm),
])
def test_single_request_is_locked(call):
    select, query = _locked_lookup()
    found = MagicMock(); found.scalar_one_or_none.return_value = None  # gone → 404
    db = MagicMock(); db.execute = AsyncMock(return_value=found)
    with patch.object(admin, "select", select):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(call(db, SimpleNamespace(id=1, school_id=1)))
    assert exc.value.status_code == 404
    query.with_for_update.assert_called_once()


def test_reject_all_locks_the_pending_rows():
    select, query = _locked_lookup()
    found = MagicMock(); found.scalars.return_value.all.return_value = []
    db = MagicMock(); db.execute = AsyncMock(return_value=found)
    with patch.object(admin, "select", select):
        try:
            asyncio.run(admin.delete_all_pending_users(db, SimpleNamespace(id=1, school_id=1)))
        except Exception:
            pass  # later steps aren't modelled; only the first query matters
    assert query.with_for_update.called
