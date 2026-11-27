"""
Deleting a test or homework takes back its XP (revoke_reference).

Falsified: make revoke_reference a no-op and both students keep their award.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.services import xp_service


def test_every_student_with_an_award_for_the_reference_is_revoked():
    result = MagicMock()
    result.all.return_value = [(1, "TEST_SCORE"), (1, "TEST_PERFECT"), (2, "TEST_SCORE")]
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    with patch.object(xp_service, "revoke_xp", new=AsyncMock(return_value=10)) as rv:
        n = asyncio.run(xp_service.revoke_reference(db, "test:7"))
    assert n == 2
    calls = {c.kwargs["student_id"]: set(c.kwargs["reasons"]) for c in rv.await_args_list}
    assert calls == {1: {"TEST_SCORE", "TEST_PERFECT"}, 2: {"TEST_SCORE"}}
    assert all(c.kwargs["reference_id"] == "test:7" for c in rv.await_args_list)


def test_nothing_to_revoke_is_fine():
    result = MagicMock()
    result.all.return_value = []
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    with patch.object(xp_service, "revoke_xp", new=AsyncMock()) as rv:
        assert asyncio.run(xp_service.revoke_reference(db, "homework:9")) == 0
    rv.assert_not_awaited()
