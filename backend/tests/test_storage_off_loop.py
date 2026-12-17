"""MinIO calls run on a worker thread (2026-12-17): the client is synchronous,
and called from the async helpers it held every request on the server."""
import asyncio
import threading
import time

from app.services import storage_service


class _SlowClient:
    """Stands in for MinIO: each call takes 0.2 s and records its thread."""

    def __init__(self):
        self.threads = []

    def _call(self, *a, **kw):
        self.threads.append(threading.get_ident())
        time.sleep(0.2)

    put_object = remove_object = _call

    def list_objects(self, *a, **kw):
        self._call()
        return []


def test_storage_calls_leave_the_loop_free(monkeypatch):
    fake = _SlowClient()
    monkeypatch.setattr(storage_service, "_get_client", lambda: fake)

    async def main():
        ticks = 0
        work = asyncio.gather(
            storage_service.upload_file("b", "k.png", b"x"),
            storage_service.delete_file("b", "k.png"),
            storage_service.delete_prefix("b", "k"))
        task = asyncio.ensure_future(work)
        while not task.done():
            await asyncio.sleep(0.01)
            ticks += 1
        await task
        return ticks, threading.get_ident()

    start = time.monotonic()
    ticks, loop_thread = asyncio.run(main())
    assert len(fake.threads) == 3
    assert loop_thread not in fake.threads
    assert ticks >= 5
    # The three ran side by side, not one after another.
    assert time.monotonic() - start < 0.5
