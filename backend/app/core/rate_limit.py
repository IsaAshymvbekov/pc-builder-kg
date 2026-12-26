"""Fixed-window limiter. Redis when reachable, otherwise per-process memory."""
import logging
import time

import redis
from fastapi import Request

from app.core.config import get_settings
from app.core.errors import TooManyRequests

log = logging.getLogger(__name__)
_memory: dict[str, int] = {}
_client: redis.Redis | None = None


def _hit(key: str, window: int) -> int:
    global _client
    try:
        if _client is None:
            _client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=0.3,
                                           socket_connect_timeout=0.3)
        pipe = _client.pipeline()
        pipe.incr(key)
        pipe.expire(key, window)
        return int(pipe.execute()[0])
    except redis.RedisError:
        log.warning("rate limiter: redis unavailable, using process memory")
        if len(_memory) > 10_000:
            _memory.clear()
        _memory[key] = _memory.get(key, 0) + 1
        return _memory[key]


def rate_limit(name: str, limit: int, window: int = 60):
    def dependency(request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
        ip = request.client.host if request.client else "unknown"
        bucket = int(time.time() // window)
        if _hit(f"rl:{name}:{ip}:{bucket}", window) > limit:
            raise TooManyRequests("Слишком много запросов. Повторите через минуту.")

    return dependency
