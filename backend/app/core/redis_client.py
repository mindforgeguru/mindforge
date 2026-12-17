"""
Redis connection and pub/sub helpers.
Uses redis-py async client for both regular commands and pub/sub messaging.
"""

import asyncio
import time
import json
import logging
from typing import TYPE_CHECKING

import redis.asyncio as aioredis

from app.core.config import settings

if TYPE_CHECKING:
    from app.websockets.manager import WebSocketManager

logger = logging.getLogger(__name__)

REDIS_CHANNEL = "mindforge:events"


class RedisManager:
    def __init__(self):
        self._client: aioredis.Redis | None = None
        self._pubsub: aioredis.client.PubSub | None = None

    async def connect(self):
        """Establish Redis connection."""
        self._client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
        await self._client.ping()
        logger.info("Redis connected successfully.")

    async def disconnect(self):
        """Close Redis connection."""
        if self._pubsub:
            await self._pubsub.unsubscribe(REDIS_CHANNEL)
            await self._pubsub.close()
        if self._client:
            await self._client.aclose()
        logger.info("Redis disconnected.")

    async def publish(self, event: dict):
        """Publish an event dict to the shared Redis channel."""
        if self._client is None:
            logger.warning("Redis client not connected; skipping publish.")
            return
        await self._client.publish(REDIS_CHANNEL, json.dumps(event))

    async def _dispatch(self, ws_manager: "WebSocketManager", message: dict) -> None:
        """Fan one pub/sub message out to the matching WebSocket clients."""
        if message.get("type") != "message":
            return
        try:
            event = json.loads(message["data"])
            # "user" | "users" | "grade" | "broadcast"
            target_type = event.get("target_type")
            payload = event.get("payload", {})

            if target_type == "user":
                user_id = event.get("user_id")
                if user_id is not None:
                    await ws_manager.broadcast_to_user(user_id, payload)
            elif target_type == "users":
                user_ids = event.get("user_ids") or []
                if user_ids:
                    await ws_manager.broadcast_to_users(user_ids, payload)
            elif target_type == "grade":
                grade = event.get("grade")
                if grade is not None:
                    await ws_manager.broadcast_to_grade(grade, payload)
            elif target_type == "broadcast":
                await ws_manager.broadcast_all(payload)
        except Exception as e:
            logger.error(f"Redis subscriber error: {e}")

    async def start_subscriber(self, ws_manager: "WebSocketManager",
                               max_backoff: float = 30.0):
        """
        Subscribe to Redis channel and fan out messages to WebSocket clients.
        This coroutine runs as a background task for the lifetime of the server.

        If the connection drops (Redis restarted, network blip) it subscribes
        again with backoff. It used to end on the first ConnectionError, which
        silently stopped every live update until the backend was restarted.
        Cancel the task to stop it (shutdown does).
        """
        delay = 1.0
        while True:
            pubsub = None
            try:
                pubsub = self._client.pubsub()
                self._pubsub = pubsub
                await pubsub.subscribe(REDIS_CHANNEL)
                logger.info(f"Redis subscriber listening on channel: {REDIS_CHANNEL}")
                delay = 1.0
                async for message in pubsub.listen():
                    await self._dispatch(ws_manager, message)
                # listen() ending without an error is still a lost subscription.
                raise ConnectionError("pub/sub stream ended")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning("Redis subscriber lost its connection (%s); "
                               "re-subscribing in %.0fs", e, delay)
                if pubsub is not None:
                    try:
                        await pubsub.aclose()
                    except Exception:
                        pass
                await asyncio.sleep(delay)
                delay = min(delay * 2, max_backoff)

    async def set_cache(self, key: str, value: str, expire_seconds: int = 3600):
        """Set a cache value with optional TTL."""
        if self._client:
            await self._client.set(key, value, ex=expire_seconds)

    async def get_cache(self, key: str) -> str | None:
        """Get a cached value."""
        if self._client:
            return await self._client.get(key)
        return None

    async def delete_cache(self, key: str):
        """Delete a cache entry."""
        if self._client:
            await self._client.delete(key)

    async def rate_limit(self, key: str, max_attempts: int, window_seconds: int) -> bool:
        """Increment a counter for `key`. Returns True if the limit is exceeded.
        Fails open (returns False) when Redis is unavailable."""
        if self._client is None:
            return False
        count = await self._client.incr(key)
        if count == 1:
            await self._client.expire(key, window_seconds)
        return count > max_attempts

    # ── Refresh-token JTI blacklist ─────────────────────────────────────────

    async def revoke_jti(self, jti: str, ttl_seconds: int,
                         rotated_at: "float | None" = None) -> None:
        """Mark a refresh-token JTI as used. TTL should match the token's remaining lifetime.

        `rotated_at` (epoch seconds) marks a token consumed by rotation, so a
        later replay can be told apart from a logged-out token's stale retry.
        """
        if self._client:
            value = f"rotated:{rotated_at}" if rotated_at is not None else "1"
            await self._client.set(f"revoked_jti:{jti}", value, ex=ttl_seconds)

    async def rotated_jti_age(self, jti: str) -> "float | None":
        """Seconds since this refresh JTI was consumed by rotation, or None if it
        wasn't rotated (logout, account change) or Redis can't say. Fails open."""
        if self._client is None:
            return None
        try:
            raw = await self._client.get(f"revoked_jti:{jti}")
        except Exception as e:
            logger.warning("Redis rotated_jti_age failed, failing open: %s", e)
            return None
        if raw is None:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode()
        if not str(raw).startswith("rotated:"):
            return None
        try:
            return max(0.0, time.time() - float(str(raw).split(":", 1)[1]))
        except ValueError:
            return None

    async def is_jti_revoked(self, jti: str) -> bool:
        """Return True if this JTI has been blacklisted.

        Fails open (returns False) when Redis is unavailable or errors —
        consistent with rate_limit() and the access-token check. A transient
        Redis fault must not 500 every authenticated request; the trade-off is
        that a revoked refresh token may be honoured until it expires during an
        outage."""
        if self._client is None:
            return False
        try:
            return await self._client.exists(f"revoked_jti:{jti}") == 1
        except Exception as e:
            logger.warning("Redis is_jti_revoked failed, failing open: %s", e)
            return False

    # ── Access-token revocation (logout blacklist) ─────────────────────────

    async def revoke_access_jti(self, jti: str, ttl_seconds: int) -> None:
        """Blacklist an access token JTI until it naturally expires."""
        if self._client:
            await self._client.set(f"revoked_access:{jti}", "1", ex=ttl_seconds)

    async def is_access_jti_revoked(self, jti: str) -> bool:
        """Return True if this access token has been revoked (user logged out).

        Fails open (returns False) when Redis is unavailable or errors, so a
        transient Redis fault doesn't 500 every authenticated request. Access
        tokens are short-lived (≤ JWT_EXPIRE_MINUTES), so the window in which a
        logged-out token could be honoured during an outage is bounded."""
        if self._client is None:
            return False
        try:
            return await self._client.exists(f"revoked_access:{jti}") == 1
        except Exception as e:
            logger.warning("Redis is_access_jti_revoked failed, failing open: %s", e)
            return False

    # ── Idempotency keys (replay protection) ──────────────────────────────

    async def consume_idempotency_key(self, key: str, ttl_seconds: int = 60) -> bool:
        """
        Atomically claim an idempotency key.
        Returns True if the key was fresh (first time seen) — request should proceed.
        Returns False if the key already exists — this is a duplicate/replayed request.
        """
        if self._client is None:
            return True  # fail open when Redis is unavailable
        # SET NX: only sets if not already present; returns True on success
        result = await self._client.set(f"idem:{key}", "1", ex=ttl_seconds, nx=True)
        return result is True  # None means key already existed

    async def release_idempotency_key(self, key: str) -> None:
        """Give back a claimed key when the write it guarded did not land, so
        the client's retry with the same key is not refused as a duplicate."""
        if self._client is None:
            return
        try:
            await self._client.delete(f"idem:{key}")
        except Exception:
            pass

    # ── MPIN brute-force lockout ────────────────────────────────────────────
    # Two layers so throttling brute force doesn't hand attackers a way to lock
    # a victim out of their own account (account-lockout DoS):
    #   • Per-(user, IP): 5 fails from one IP locks *that IP* against the account
    #     for 15 min. Stops single-source brute force without touching the real
    #     user, who logs in from a different IP.
    #   • Per-user global backstop: 50 fails from *any* source in the window
    #     locks the account outright — a much higher bar, reserved for a
    #     distributed attack that the per-IP limit alone wouldn't stop.
    _LOCKOUT_MAX          = 5          # per-IP failed attempts before that IP is locked
    _GLOBAL_LOCKOUT_MAX   = 50         # account-wide failed attempts before a full lock
    _LOCKOUT_TTL          = 15 * 60    # 15 minutes in seconds

    async def record_failed_login(self, user_id: int, ip: str) -> bool:
        """Increment the failed-login counters for (user_id, ip).
        Returns True if the account is now locked for this caller."""
        if self._client is None:
            return False

        # Layer 1 — per-(user, IP) lock.
        ip_key = f"failed_logins:{user_id}:{ip}"
        ip_count = await self._client.incr(ip_key)
        if ip_count == 1:
            await self._client.expire(ip_key, self._LOCKOUT_TTL)
        locked = False
        if ip_count >= self._LOCKOUT_MAX:
            await self._client.set(
                f"lockout:user:{user_id}:{ip}", "1", ex=self._LOCKOUT_TTL)
            locked = True

        # Layer 2 — per-user global backstop against distributed attacks.
        g_key = f"failed_logins_global:{user_id}"
        g_count = await self._client.incr(g_key)
        if g_count == 1:
            await self._client.expire(g_key, self._LOCKOUT_TTL)
        if g_count >= self._GLOBAL_LOCKOUT_MAX:
            await self._client.set(
                f"lockout:user:{user_id}", "1", ex=self._LOCKOUT_TTL)
            locked = True

        return locked

    async def is_user_locked_out(self, user_id: int, ip: str) -> bool:
        """True if this caller is locked out — either their IP is locked against
        the account, or the account is under a global (distributed-attack) lock."""
        if self._client is None:
            return False
        if await self._client.exists(f"lockout:user:{user_id}:{ip}") == 1:
            return True
        return await self._client.exists(f"lockout:user:{user_id}") == 1

    async def clear_failed_logins(self, user_id: int, ip: str) -> None:
        """Clear failure counters and locks after a successful login. Success
        requires the correct MPIN, so it's safe to lift the global lock too."""
        if self._client:
            await self._client.delete(
                f"failed_logins:{user_id}:{ip}",
                f"lockout:user:{user_id}:{ip}",
                f"failed_logins_global:{user_id}",
                f"lockout:user:{user_id}",
            )


redis_manager = RedisManager()
