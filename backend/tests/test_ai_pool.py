"""Claude calls use their own threads (2026-12-17): a dozen long AI calls on
the shared pool would queue PDF downloads, uploads and pictures behind them.
The Claude call itself is faked: nothing here reaches the network."""
import asyncio
import os
import threading
import time

from app.core.config import settings
from app.services import ai_service

STUCK = min(32, (os.cpu_count() or 1) + 4) + 4  # more than the shared pool


def test_long_ai_calls_leave_the_shared_pool_free(monkeypatch):
    release = threading.Event()
    started = []

    def stuck_stream(*a, **kw):
        started.append(1)
        release.wait(10)
        return "ok"

    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-test-not-real")
    monkeypatch.setattr(ai_service, "_claude_stream_text", stuck_stream)
    monkeypatch.setattr(ai_service, "_anthropic_client", object(), raising=False)

    async def main():
        calls = [asyncio.create_task(ai_service.claude_generate("p"))
                 for _ in range(STUCK)]
        deadline = time.monotonic() + 2
        while len(started) < STUCK and time.monotonic() < deadline:
            await asyncio.sleep(0.01)
        running = len(started)
        t = time.monotonic()
        try:
            await asyncio.wait_for(asyncio.to_thread(lambda: None), 1)
            side = time.monotonic() - t
        except asyncio.TimeoutError:
            side = None  # queued behind the stuck calls
        release.set()
        return running, side, await asyncio.gather(*calls)

    running, side, results = asyncio.run(main())
    assert running == STUCK  # none queued waiting for a thread
    assert side is not None and side < 0.5
    assert results == ["ok"] * STUCK
