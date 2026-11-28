"""WebSocket fan-out.

Each API process keeps its own subscriptions. Committed events are published to Redis
(``orbit:events``) so every process relays them to its local sockets; without Redis the
process dispatches directly (single-instance deployments, tests).
"""

import asyncio
import contextlib
import json
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

from app.core.config import get_settings
from app.core.logging import log
from app.realtime.events import register_publisher

REDIS_CHANNEL = "orbit:events"


class Hub:
    def __init__(self) -> None:
        self.channels: dict[str, set[WebSocket]] = defaultdict(set)
        self.loop: asyncio.AbstractEventLoop | None = None
        self._redis = None

    def attach_loop(self) -> None:
        self.loop = asyncio.get_running_loop()

    def subscribe(self, channel: str, ws: WebSocket) -> None:
        self.channels[channel].add(ws)

    def unsubscribe(self, channel: str, ws: WebSocket) -> None:
        self.channels.get(channel, set()).discard(ws)

    def drop(self, ws: WebSocket) -> None:
        for subs in self.channels.values():
            subs.discard(ws)

    async def dispatch(self, channel: str, payload: dict[str, Any]) -> None:
        dead = []
        for ws in list(self.channels.get(channel, ())):
            try:
                await ws.send_json({"channel": channel, **payload})
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.drop(ws)

    # Called from worker threads after a DB commit.
    def publish(self, channel: str, payload: dict[str, Any]) -> None:
        if self._redis is not None:
            try:
                self._redis.publish(REDIS_CHANNEL, json.dumps({"channel": channel, "payload": payload}))
                return
            except Exception as exc:
                log.warning("redis_publish_failed", error=str(exc))
        if self.loop is not None and self.channels.get(channel):
            asyncio.run_coroutine_threadsafe(self.dispatch(channel, payload), self.loop)

    async def run_redis_listener(self) -> None:
        url = get_settings().redis_url
        if not url:
            return
        import redis
        import redis.asyncio as aioredis

        try:
            self._redis = redis.Redis.from_url(url, socket_connect_timeout=0.5)
            self._redis.ping()
        except Exception as exc:
            log.warning("realtime_redis_unavailable", error=str(exc))
            self._redis = None
            return
        client = aioredis.Redis.from_url(url)
        pubsub = client.pubsub()
        await pubsub.subscribe(REDIS_CHANNEL)
        try:
            async for message in pubsub.listen():
                if message.get("type") != "message":
                    continue
                with contextlib.suppress(Exception):
                    data = json.loads(message["data"])
                    await self.dispatch(data["channel"], data["payload"])
        finally:
            with contextlib.suppress(Exception):
                await pubsub.close()
                await client.aclose()


hub = Hub()
register_publisher(hub.publish)
