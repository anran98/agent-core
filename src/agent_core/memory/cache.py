"""Redis cache layer for hot memories."""

import hashlib
import json

import redis.asyncio as aioredis

from agent_core.memory.models import Memory


class MemoryCache:
    def __init__(self, redis_client: aioredis.Redis):
        self.redis = redis_client

    async def get(self, key: str) -> list[Memory] | None:
        raw = await self.redis.get(key)
        if raw is None:
            return None
        data = json.loads(raw)
        return [Memory(**m) for m in data]

    async def set(self, key: str, memories: list[Memory], ttl: int = 3600):
        data = json.dumps([m.model_dump(mode="json") for m in memories])
        await self.redis.set(key, data, ex=ttl)

    @staticmethod
    def cache_key(user_id: str, query: str) -> str:
        h = hashlib.md5(query.encode()).hexdigest()[:12]
        return f"memory:recall:{user_id}:{h}"
