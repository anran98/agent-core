"""Graceful degradation when Redis is unavailable."""

import logging
from typing import Any

logger = logging.getLogger(__name__)


class RedisFallback:
    """Wraps Redis operations with graceful degradation.

    When Redis is down, operations return safe defaults
    instead of raising exceptions.
    """

    def __init__(self, redis):
        self._redis = redis

    async def get(self, key: str) -> Any | None:
        try:
            return await self._redis.get(key)
        except Exception:
            logger.warning("Redis GET failed for key=%s, returning None", key)
            return None

    async def set(self, key: str, value: Any, **kwargs) -> bool:
        try:
            await self._redis.set(key, value, **kwargs)
            return True
        except Exception:
            logger.warning("Redis SET failed for key=%s", key)
            return False

    async def publish(self, channel: str, message: str) -> bool:
        try:
            await self._redis.publish(channel, message)
            return True
        except Exception:
            logger.warning("Redis PUBLISH failed for channel=%s", channel)
            return False

    async def is_available(self) -> bool:
        try:
            await self._redis.ping()
            return True
        except Exception:
            return False
