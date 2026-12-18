"""An open live connection closes when its school is suspended (2026-12-18).

HTTP requests and token refresh already refused a suspended school, but the
WebSocket's handshake and 30 s recheck looked only at the user, so a socket
opened before suspension kept receiving the school's live events.
"""
import inspect
import pathlib


def test_socket_account_check_includes_the_school():
    src = pathlib.Path(__file__).resolve().parents[1].joinpath("main.py").read_text()
    start = src.index("async def _ws_account_allows(")
    body = src[start:src.index("\nWS_RECHECK_SECONDS", start)]
    assert "is_school_active_cached(" in body
    assert "user.school_id is not None" in body  # the owner has no school
