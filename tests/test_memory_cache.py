"""Tests for memory cache."""

import json
import pytest
from unittest.mock import AsyncMock

from agent_core.memory.cache import MemoryCache
from agent_core.memory.models import Memory


@pytest.fixture
def mock_redis():
    return AsyncMock()


@pytest.fixture
def cache(mock_redis):
    return MemoryCache(mock_redis)


def test_cache_key_format():
    key = MemoryCache.cache_key("user-1", "some query")
    assert key.startswith("memory:recall:user-1:")
    assert len(key) > len("memory:recall:user-1:")


def test_cache_key_deterministic():
    k1 = MemoryCache.cache_key("user-1", "hello")
    k2 = MemoryCache.cache_key("user-1", "hello")
    assert k1 == k2


def test_cache_key_different_queries():
    k1 = MemoryCache.cache_key("user-1", "hello")
    k2 = MemoryCache.cache_key("user-1", "world")
    assert k1 != k2


@pytest.mark.asyncio
async def test_cache_get_miss(cache, mock_redis):
    mock_redis.get.return_value = None
    result = await cache.get("memory:recall:u:abc")
    assert result is None


@pytest.mark.asyncio
async def test_cache_set_and_get(cache, mock_redis):
    memories = [
        Memory(id="m1", content="Test memory", scope="user", owner_id="u1", source="agent"),
    ]

    await cache.set("test-key", memories, ttl=60)
    mock_redis.set.assert_called_once()

    # Simulate get by returning what was set
    call_args = mock_redis.set.call_args
    stored_data = call_args[0][1]

    mock_redis.get.return_value = stored_data
    result = await cache.get("test-key")

    assert result is not None
    assert len(result) == 1
    assert result[0].id == "m1"
    assert result[0].content == "Test memory"


@pytest.mark.asyncio
async def test_cache_set_ttl(cache, mock_redis):
    memories = [Memory(id="m1", content="test", scope="user", owner_id="u1", source="agent")]
    await cache.set("key", memories, ttl=300)
    mock_redis.set.assert_called_once()
    _, kwargs = mock_redis.set.call_args
    assert kwargs["ex"] == 300
