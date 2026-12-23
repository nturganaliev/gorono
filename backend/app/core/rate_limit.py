"""Fixed-window limits in Redis. Without Redis the protected endpoints refuse to run."""

import hashlib
from dataclasses import dataclass
from functools import lru_cache

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.errors import AppError


@dataclass(frozen=True)
class Limit:
    scope: str
    subject: str
    maximum: int
    seconds: int = 900


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(
        get_settings().redis_url.get_secret_value(), socket_connect_timeout=3, socket_timeout=3
    )


def enforce(*limits: Limit) -> None:
    keys = [
        # Hashed: the subject is an email or IP address.
        f"ratelimit:{get_settings().app_env}:{limit.scope}:"
        f"{hashlib.sha256(limit.subject.encode()).hexdigest()}"
        for limit in limits
    ]
    try:
        with get_redis().pipeline() as pipe:
            for key, limit in zip(keys, limits, strict=True):
                pipe.set(key, 0, ex=limit.seconds, nx=True)
                pipe.incr(key)
            counts = pipe.execute()[1::2]
    except RedisError as exc:
        raise AppError(503, "service_unavailable", "Try again later") from exc
    exceeded = [lim for lim, count in zip(limits, counts, strict=True) if int(count) > lim.maximum]
    if exceeded:
        retry_after = str(max(lim.seconds for lim in exceeded))
        raise AppError(
            429, "rate_limited", "Too many requests", headers={"Retry-After": retry_after}
        )
