import logging

import redis

from app.core.config import get_settings
from app.core.errors import AppError

log = logging.getLogger("collectflow")


def hit(key: str, limit: int, window_seconds: int) -> None:
    """Fixed-window counter. Fails open (and logs) if Redis is unavailable."""
    try:
        client = redis.from_url(get_settings().redis_url, socket_timeout=1)
        count, _ = client.pipeline().incr(f"rl:{key}").expire(f"rl:{key}", window_seconds, nx=True).execute()
    except redis.RedisError:
        log.warning("rate limiter unavailable")
        return
    if count > limit:
        raise AppError("Too many attempts. Please wait and try again.", code="rate_limited", status_code=429)
