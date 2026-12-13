# apps/api/app/core/idempotency.py
import json
from typing import Any
from fastapi import Header, HTTPException, status
from redis.asyncio import Redis


class IdempotencyGuard:
    """Prevents duplicate mutations when mobile clients retry timed-out requests."""

    def __init__(self, redis: Redis, ttl_seconds: int = 86400) -> None:
        self.redis = redis
        self.ttl = ttl_seconds

    async def acquire_or_get_cached(self, scope: str, key: str) -> dict[str, Any] | None:
        redis_key = f"idemp:{scope}:{key}"
        # Atomic lock to prevent two identical concurrent requests racing
        acquired = await self.redis.set(redis_key, "IN_FLIGHT", nx=True, ex=30)
        if acquired:
            return None

        existing = await self.redis.get(redis_key)
        if existing == "IN_FLIGHT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Request with this Idempotency-Key is currently processing.",
            )
        if existing is not None:
            return dict(json.loads(existing))
        return None

    async def save_response(self, scope: str, key: str, payload: dict[str, Any]) -> None:
        redis_key = f"idemp:{scope}:{key}"
        await self.redis.set(redis_key, json.dumps(payload, default=str), ex=self.ttl)


def require_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str:
    if not idempotency_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required Idempotency-Key header.",
        )
    return idempotency_key