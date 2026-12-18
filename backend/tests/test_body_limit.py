"""Request bodies are capped before anything reads them (2026-12-18).

Prod has no nginx, and a 1.5 GB upload to the 5 MB photo route landed on disk
(14 s, 1.5 GB) before the route refused it.
"""
import asyncio

from app.core import body_limit as bl


def _run(path, chunks, declared=None, upload=True):
    reached, sent = [], []

    async def app(scope, receive, send):
        while True:
            m = await receive()
            reached.append(len(m.get("body", b"")))
            if not m.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    msgs = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1}
            for i, c in enumerate(chunks)]

    async def receive():
        return msgs.pop(0)

    async def send(m):
        sent.append(m)

    headers = [] if declared is None else [(b"content-length", str(declared).encode())]
    headers.append((b"content-type", b"multipart/form-data; boundary=x" if upload
                    else b"application/json"))
    scope = {"type": "http", "path": path, "headers": headers}
    asyncio.run(bl.BodySizeLimitMiddleware(app)(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    return status, reached


MB = 1024 * 1024


def test_a_declared_oversize_body_is_refused_unread():
    status, reached = _run("/api/student/profile/picture", [b""], declared=61 * MB)
    assert status == 413 and reached == []


def test_an_undeclared_body_is_cut_off_at_the_cap():
    status, reached = _run("/x", [b"a" * MB] * 70)
    assert status == 413
    assert sum(reached) <= bl.DEFAULT_MAX_BYTES  # reading stopped at the cap


def test_a_normal_body_passes():
    assert _run("/x", [b"a" * MB] * 5, declared=5 * MB) == (200, [MB] * 5)


def test_old_test_uploads_keep_their_larger_allowance():
    status, _ = _run("/api/teacher/database/old-tests/upload", [b""], declared=400 * MB)
    assert status == 200


def test_json_bodies_get_the_smaller_cap():
    # 2026-12-18: a 59 MB JSON body passed and was parsed whole into memory.
    status, reached = _run("/x", [b""], declared=9 * MB, upload=False)
    assert status == 413 and reached == []
    status, _ = _run("/x", [b"a" * MB] * 4, declared=4 * MB, upload=False)
    assert status == 200
