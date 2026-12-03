"""One client that stops reading must not hold up anyone else's live updates."""
import asyncio

import pytest

from app.websockets import manager as m


class Sock:
    def __init__(self, stuck=False):
        self.stuck, self.sent, self.closed = stuck, [], False

    async def accept(self):
        pass

    async def send_text(self, t):
        if self.stuck:
            await asyncio.sleep(3600)
        self.sent.append(t)

    async def close(self, code=1000):
        self.closed = True


@pytest.mark.asyncio
async def test_stuck_client_does_not_delay_others():
    mgr, bad, good = m.WebSocketManager(), Sock(stuck=True), Sock()
    await mgr.connect(bad, 1)
    await mgr.connect(good, 2)
    await asyncio.wait_for(mgr.broadcast_to_users([1, 2], {"event": "x"}), 0.5)
    await asyncio.sleep(0.05)
    assert good.sent == ['{"event": "x"}']
    await mgr.disconnect(bad, 1)
    await mgr.disconnect(good, 2)
    assert mgr._outboxes == {} and mgr.active_connections_count == 0


@pytest.mark.asyncio
async def test_full_outbox_drops_the_connection(monkeypatch):
    monkeypatch.setattr(m, "OUTBOX_LIMIT", 3)
    mgr, bad = m.WebSocketManager(), Sock(stuck=True)
    await mgr.connect(bad, 1)
    for _ in range(10):
        await mgr.broadcast_to_user(1, {"event": "x"})
    await asyncio.sleep(0.05)
    assert bad.closed
    await mgr.disconnect(bad, 1)


@pytest.mark.asyncio
async def test_send_timeout_drops_the_connection(monkeypatch):
    monkeypatch.setattr(m, "SEND_TIMEOUT_SECONDS", 0.05)
    mgr, bad = m.WebSocketManager(), Sock(stuck=True)
    await mgr.connect(bad, 1)
    await mgr.broadcast_to_user(1, {"event": "x"})
    await asyncio.sleep(0.2)
    assert bad.closed
    await mgr.disconnect(bad, 1)


@pytest.mark.asyncio
async def test_order_kept_and_every_tab_served():
    mgr, a, b = m.WebSocketManager(), Sock(), Sock()
    await mgr.connect(a, 1)
    await mgr.connect(b, 1)
    for i in range(5):
        await mgr.broadcast_to_user(1, {"n": i})
    await asyncio.sleep(0.05)
    assert a.sent == b.sent == [f'{{"n": {i}}}' for i in range(5)]
    await mgr.disconnect(a, 1)
    await mgr.disconnect(b, 1)


@pytest.mark.asyncio
async def test_connection_limit_closes_the_oldest(monkeypatch):
    monkeypatch.setattr(m, "MAX_CONNECTIONS_PER_USER", 3)
    mgr, socks, other = m.WebSocketManager(), [Sock() for _ in range(5)], Sock()
    await mgr.connect(other, 2)
    for s in socks:
        await mgr.connect(s, 1)
    await mgr.broadcast_to_users([1, 2], {"n": 1})
    await asyncio.sleep(0.05)
    assert [s.closed for s in socks] == [True, True, False, False, False]
    assert [len(s.sent) for s in socks] == [0, 0, 1, 1, 1]
    assert not other.closed and other.sent
    for s in socks:  # their endpoint loops unregister, closed or not
        await mgr.disconnect(s, 1)
    await mgr.disconnect(other, 2)
    assert mgr._outboxes == {} and mgr.connected_users == []
