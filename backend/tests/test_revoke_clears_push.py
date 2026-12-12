"""Ending every session also stops pushes to the old phone.

QA 2026-12-12: after an admin reset a student's MPIN, the old phone's sign-in
was dead but its push token stayed on the account, so it kept getting
notifications.
"""

from types import SimpleNamespace

from app.core.security import revoke_all_sessions


def test_revoke_all_sessions_clears_the_push_token():
    user = SimpleNamespace(tokens_valid_after=None, fcm_token="LOST-PHONE")
    revoke_all_sessions(user)
    assert user.fcm_token is None
    assert user.tokens_valid_after is not None
