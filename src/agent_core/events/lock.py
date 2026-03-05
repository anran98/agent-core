"""Distributed lock using Redis."""

import redis.asyncio as aioredis


class ProcessLock:
    """Ensure only one agent runs per process at a time."""

    def __init__(self, redis_client: aioredis.Redis, default_ttl: int = 60):
        self.redis = redis_client
        self.default_ttl = default_ttl

    async def acquire(self, process_id: str, ttl: int | None = None) -> bool:
        """Try to acquire lock. Returns True if acquired."""
        return bool(
            await self.redis.set(
                f"lock:process:{process_id}",
                "1",
                nx=True,
                ex=ttl or self.default_ttl,
            )
        )

    async def release(self, process_id: str):
        """Release lock."""
        await self.redis.delete(f"lock:process:{process_id}")

    async def extend(self, process_id: str, ttl: int | None = None) -> bool:
        """Extend lock TTL. Returns True if lock exists and was extended."""
        return bool(
            await self.redis.expire(
                f"lock:process:{process_id}",
                ttl or self.default_ttl,
            )
        )

    async def is_locked(self, process_id: str) -> bool:
        return bool(await self.redis.exists(f"lock:process:{process_id}"))
