"""Pushes leave the event loop free, and background pushes are held until
they finish (2026-12-17). Firebase is faked; nothing is sent."""
import asyncio
import gc
import time
from types import SimpleNamespace

from app.services import notification_service as ns


class _FakeMessaging:
    """Stands in for firebase_admin.messaging: each call blocks 0.3 s."""

    def __init__(self):
        self.calls = 0

    def __getattr__(self, name):  # Message, Notification, AndroidConfig, ...
        return lambda *a, **kw: SimpleNamespace(**kw)

    def send_each_for_multicast(self, message):
        time.sleep(0.3)
        self.calls += 1
        n = len(message.tokens)
        return SimpleNamespace(success_count=n, failure_count=0)


def test_a_school_wide_push_leaves_the_loop_free(monkeypatch):
    fake = _FakeMessaging()
    monkeypatch.setattr(ns, "_init", lambda: True)
    monkeypatch.setattr(ns, "_messaging", fake, raising=False)

    async def main():
        ticks = 0
        send = asyncio.create_task(
            ns.send_to_tokens([f"t{i}" for i in range(900)], "Title", "Body"))
        while not send.done():
            await asyncio.sleep(0.01)
            ticks += 1
        return ticks, send.result()

    ticks, sent = asyncio.run(main())
    assert sent == 900 and fake.calls == 2  # two batches of up to 500
    assert ticks >= 20  # ~0.6 s of sending, the loop free throughout


def test_a_spawned_push_is_held_until_it_finishes(monkeypatch):
    fake = _FakeMessaging()
    monkeypatch.setattr(ns, "_init", lambda: True)
    monkeypatch.setattr(ns, "_messaging", fake, raising=False)

    async def main():
        ns.spawn(ns.send_to_tokens(["a", "b"], "T", "B"))  # no reference kept
        gc.collect()
        assert len(ns._running) == 1
        while ns._running:
            await asyncio.sleep(0.01)
        return fake.calls

    assert asyncio.run(main()) == 1
