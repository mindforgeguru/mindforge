"""
WebSocket Connection Manager for MIND FORGE.

Manages per-user and per-grade WebSocket connections.
Works alongside Redis pub/sub so events are fan-out across
multiple backend instances (horizontal scaling).
"""

import asyncio
import json
import logging
from collections import defaultdict
from typing import Dict, List, Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


# Events waiting for one connection. A phone that stopped reading this far back
# is gone or stuck; it is dropped and refreshes when it reconnects.
OUTBOX_LIMIT = 100
SEND_TIMEOUT_SECONDS = 10
# Open connections per user, per server process. Plenty for several devices and
# tabs; one sign-in could otherwise open thousands (about 150 KB each).
MAX_CONNECTIONS_PER_USER = 20


class _Outbox:
    """One connection's queue and the task that writes it.

    Events used to be sent straight from the Redis subscriber, one socket after
    another: a client that stopped reading held up live updates for everybody
    on the instance until its keepalive timed out.
    """

    def __init__(self, websocket: WebSocket):
        self.websocket = websocket
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=OUTBOX_LIMIT)
        self.task = asyncio.create_task(self._write())

    async def _write(self):
        try:
            while True:
                message = await self.queue.get()
                await asyncio.wait_for(
                    self.websocket.send_text(message), SEND_TIMEOUT_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("Dropping a live connection: %s", type(e).__name__)
            await self.abort()

    async def abort(self):
        """Close the socket; its endpoint loop then unregisters it."""
        try:
            await asyncio.wait_for(self.websocket.close(code=1013), 1)
        except Exception:
            pass


class WebSocketManager:
    """
    Maintains two indexes:
    - _user_connections: user_id → set of active WebSockets (multiple tabs)
    - _grade_connections: grade → set of user_ids in that grade
    """

    def __init__(self):
        # user_id → list of WebSocket connections (user may have multiple tabs)
        self._user_connections: Dict[int, List[WebSocket]] = defaultdict(list)
        self._closing: Set[asyncio.Task] = set()
        self._outboxes: Dict[WebSocket, _Outbox] = {}
        # grade → set of user_ids currently connected in that grade
        self._grade_users: Dict[int, Set[int]] = defaultdict(set)

    async def connect(self, websocket: WebSocket, user_id: int, grade: int = None):
        """Accept and register a new WebSocket connection."""
        await websocket.accept()
        connections = self._user_connections[user_id]
        # The oldest goes, not the newest: someone holding every slot must not
        # be able to lock the user's own phone out.
        while len(connections) >= MAX_CONNECTIONS_PER_USER:
            oldest = connections.pop(0)
            logger.info("Too many live connections for user %s: closing the oldest", user_id)
            self._drop(oldest)
        connections.append(websocket)
        self._outboxes[websocket] = _Outbox(websocket)
        if grade is not None:
            self._grade_users[grade].add(user_id)
        logger.info(f"WebSocket connected: user_id={user_id}, grade={grade}")

    async def disconnect(self, websocket: WebSocket, user_id: int, grade: int = None):
        """Remove a WebSocket connection from all indexes."""
        outbox = self._outboxes.pop(websocket, None)
        if outbox is not None:
            outbox.task.cancel()
        connections = self._user_connections.get(user_id, [])
        if websocket in connections:
            connections.remove(websocket)
        if not connections:
            self._user_connections.pop(user_id, None)
        if grade is not None:
            grade_users = self._grade_users.get(grade, set())
            if user_id in grade_users and user_id not in self._user_connections:
                grade_users.discard(user_id)
        logger.info(f"WebSocket disconnected: user_id={user_id}")

    def _drop(self, websocket: WebSocket):
        """Stop sending to a connection and close it in the background."""
        outbox = self._outboxes.pop(websocket, None)
        if outbox is None:
            return
        outbox.task.cancel()
        task = asyncio.create_task(outbox.abort())
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    async def broadcast_to_user(self, user_id: int, event: dict):
        """
        Queue an event for ALL WebSocket connections of a specific user.
        Never waits for a client.
        """
        message = json.dumps(event)
        # A copy: the list changes as connections come and go.
        for ws in list(self._user_connections.get(user_id, [])):
            outbox = self._outboxes.get(ws)
            if outbox is None:
                continue
            try:
                outbox.queue.put_nowait(message)
            except asyncio.QueueFull:
                logger.warning("Dropping a live connection of user %s: not reading", user_id)
                self._drop(ws)

    async def broadcast_to_users(self, user_ids: List[int], event: dict):
        """
        Send an event to an explicit list of users.

        This is the path class-wide events take: recipients are resolved
        from the database at publish time (see `realtime_service`) rather
        than from a per-connection grade index, so parents with children in
        several grades and staff who span grades are addressed correctly and
        events never leak across schools.
        """
        for user_id in user_ids:
            await self.broadcast_to_user(user_id, event)

    async def broadcast_to_grade(self, grade: int, event: dict):
        """
        Send an event to all connected users in a specific grade.
        Fetches all user_ids registered under that grade.

        Deprecated: the grade index is only populated by `register_grade`,
        which the WebSocket endpoint does not call. Prefer
        `realtime_service.publish_to_grade`, which resolves the audience
        from the database.
        """
        user_ids = list(self._grade_users.get(grade, set()))
        for user_id in user_ids:
            await self.broadcast_to_user(user_id, event)

    async def broadcast_all(self, event: dict):
        """Send an event to every connected WebSocket client."""
        all_user_ids = list(self._user_connections.keys())
        for user_id in all_user_ids:
            await self.broadcast_to_user(user_id, event)

    def register_grade(self, user_id: int, grade: int):
        """Register a user under a grade bucket (used when grade is known after auth)."""
        self._grade_users[grade].add(user_id)

    @property
    def active_connections_count(self) -> int:
        return sum(len(conns) for conns in self._user_connections.values())

    @property
    def connected_users(self) -> List[int]:
        return list(self._user_connections.keys())


# Singleton instance shared across the application
ws_manager = WebSocketManager()
