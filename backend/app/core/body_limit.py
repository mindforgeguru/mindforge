"""A cap on request bodies, before anything reads them.

Prod runs uvicorn directly (no nginx), and Starlette writes a whole multipart
upload to a temp file before the route runs. Each route then refused an
oversized file, but only after the body had landed: a 1.5 GB upload to the
5 MB photo route took 14 s and 1.5 GB of disk first (2026-12-18), so a few at
once could fill the container's disk. Requests are now refused from their
Content-Length at once, and a body sent without one is cut off at the cap.
"""
import json

# The largest legitimate upload is a 50 MB deck; multipart framing adds a
# little. Old-test uploads take up to 20 files of 25 MB each.
DEFAULT_MAX_BYTES = 60 * 1024 * 1024
PATH_MAX_BYTES = {
    "/api/teacher/database/old-tests/upload": 20 * 25 * 1024 * 1024 + 10 * 1024 * 1024,
}

# Anything but a file upload (JSON forms) is read whole into memory and becomes
# Python objects several times its size. The largest legitimate one is a test
# submission: 200 answers x 5,000 characters, ~3 MB in Hindi (2026-12-18).
NON_UPLOAD_MAX_BYTES = 8 * 1024 * 1024


class _TooLarge(Exception):
    pass


def _limit_for(path: str) -> int:
    return PATH_MAX_BYTES.get(path.rstrip("/") or "/", DEFAULT_MAX_BYTES)


async def _send_413(send, limit: int) -> None:
    body = json.dumps({"detail": f"Request too large. Maximum allowed size is "
                                 f"{limit // (1024 * 1024)} MB."}).encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                            (b"connection", b"close")]})
    await send({"type": "http.response.body", "body": body})


class BodySizeLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = _limit_for(scope.get("path", ""))
        declared = 0
        upload = False
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = 0
            elif name == b"content-type":
                upload = value.lower().startswith(b"multipart/form-data")
        if not upload:
            limit = min(limit, NON_UPLOAD_MAX_BYTES)
        if declared > limit:
            return await _send_413(send, limit)

        seen = 0
        cut = False      # the body passed the cap and reading stopped
        started = False  # a response has begun going out

        async def capped_receive():
            nonlocal seen, cut
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    cut = True
                    raise _TooLarge()
            return message

        async def tracking_send(message):
            nonlocal started
            if cut:
                # FastAPI turns a failed body read into its own 400 ("error
                # parsing the body"); send the real reason instead.
                if message["type"] == "http.response.start" and not started:
                    started = True
                    await _send_413(send, limit)
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, capped_receive, tracking_send)
        except _TooLarge:
            if not started:
                await _send_413(send, limit)
