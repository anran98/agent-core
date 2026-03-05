import asyncio

import redis.asyncio as redis

from agent_core.config import settings

_client: redis.Redis | None = None
_lock = asyncio.Lock()


async def get_redis() -> redis.Redis:
    global _client
    if _client is None:
        async with _lock:
            if _client is None:
                _client = redis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def close_redis():
    global _client
    if _client:
        await _client.aclose()
        _client = None
