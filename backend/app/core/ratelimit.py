"""Fixed-window rate limiting backed by Redis, with an in-process fallback."""

import threading
import time
from functools import lru_cache

import redis

from app.core.config import get_settings
from app.core.errors import RateLimited
from app.core.logging import log


class _MemoryCounter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, tuple[int, float]] = {}

    def incr(self, key: str, window: int) -> int:
        now = time.monotonic()
        with self._lock:
            count, expires = self._data.get(key, (0, now + window))
            if now >= expires:
                count, expires = 0, now + window
            count += 1
            self._data[key] = (count, expires)
            if len(self._data) > 50_000:  # bound memory
                self._data = {k: v for k, v in self._data.items() if v[1] > now}
            return count

    def reset(self) -> None:
        with self._lock:
            self._data.clear()


_memory = _MemoryCounter()


@lru_cache
def get_redis() -> redis.Redis | None:
    url = get_settings().redis_url
    if not url:
        return None
    try:
        client = redis.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
        client.ping()
        return client
    except redis.RedisError as exc:
        log.warning("redis_unavailable", error=str(exc))
        return None


def hit(bucket: str, identifier: str, limit: int, window_seconds: int | None = None) -> None:
    """Count one hit; raise RateLimited when the window's limit is exceeded."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    window = window_seconds or settings.rate_limit_window_seconds
    key = f"orbit:rl:{bucket}:{identifier}:{int(time.time() // window)}"
    client = get_redis()
    count: int
    if client is not None:
        try:
            pipe = client.pipeline()
            pipe.incr(key)
            pipe.expire(key, window + 1)
            count = int(pipe.execute()[0])
        except redis.RedisError:
            count = _memory.incr(key, window)
    else:
        count = _memory.incr(key, window)
    if count > limit:
        raise RateLimited("Too many requests, please slow down.", details={"retry_after": window})


def reset_memory_limits() -> None:
    _memory.reset()
