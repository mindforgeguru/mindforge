"""Username checks hold the school lock (QA 2026-12-12): two renames to
look-alike names at once both passed and both saved."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core import username_guard


class _DB:
    async def execute(self, _query):
        r = MagicMock(); r.all.return_value = []
        return r


@pytest.mark.parametrize("check", [username_guard.username_taken,
                                   username_guard.approved_lookalike])
def test_check_takes_the_school_lock_first(check):
    lock = AsyncMock()
    with patch.object(username_guard, "_lock_school_usernames", lock):
        asyncio.run(check(_DB(), 42, "Rahul"))
    lock.assert_awaited_once()
    assert lock.await_args.args[1] == 42
