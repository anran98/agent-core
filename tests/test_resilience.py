"""Tests for retry logic and graceful degradation."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from agent_core.resilience.retry import retry_async, RetryConfig
from agent_core.resilience.fallback import RedisFallback


class TestRetryConfig:
    def test_defaults(self):
        cfg = RetryConfig()
        assert cfg.max_retries == 3
        assert cfg.base_delay == 0.1
        assert cfg.max_delay == 5.0
        assert cfg.exponential_base == 2.0

    def test_custom(self):
        cfg = RetryConfig(max_retries=5, base_delay=0.5)
        assert cfg.max_retries == 5
        assert cfg.base_delay == 0.5


class TestRetryAsync:
    @pytest.mark.asyncio
    async def test_succeeds_first_try(self):
        fn = AsyncMock(return_value="ok")
        result = await retry_async(fn, RetryConfig(base_delay=0.01))
        assert result == "ok"
        assert fn.call_count == 1

    @pytest.mark.asyncio
    async def test_retries_on_failure_then_succeeds(self):
        fn = AsyncMock(side_effect=[ConnectionError("down"), ConnectionError("down"), "ok"])
        result = await retry_async(fn, RetryConfig(max_retries=3, base_delay=0.01))
        assert result == "ok"
        assert fn.call_count == 3

    @pytest.mark.asyncio
    async def test_exhausts_retries(self):
        fn = AsyncMock(side_effect=ConnectionError("always down"))
        with pytest.raises(ConnectionError):
            await retry_async(fn, RetryConfig(max_retries=2, base_delay=0.01))
        assert fn.call_count == 2

    @pytest.mark.asyncio
    async def test_only_retries_specified_exceptions(self):
        fn = AsyncMock(side_effect=ValueError("not retriable"))
        with pytest.raises(ValueError):
            await retry_async(
                fn,
                RetryConfig(max_retries=3, base_delay=0.01),
                retry_on=(ConnectionError,),
            )
        assert fn.call_count == 1  # no retry for ValueError

    @pytest.mark.asyncio
    async def test_retries_with_args(self):
        fn = AsyncMock(side_effect=[ConnectionError("down"), "result"])
        result = await retry_async(
            fn, RetryConfig(max_retries=3, base_delay=0.01),
            args=("a", "b"),
            kwargs={"key": "val"},
        )
        assert result == "result"
        fn.assert_called_with("a", "b", key="val")


class TestRedisFallback:
    @pytest.mark.asyncio
    async def test_get_from_redis(self):
        redis = AsyncMock()
        redis.get = AsyncMock(return_value="cached_value")
        fb = RedisFallback(redis=redis)

        result = await fb.get("my_key")
        assert result == "cached_value"
        redis.get.assert_called_once_with("my_key")

    @pytest.mark.asyncio
    async def test_get_redis_down_returns_none(self):
        redis = AsyncMock()
        redis.get = AsyncMock(side_effect=ConnectionError("redis down"))
        fb = RedisFallback(redis=redis)

        result = await fb.get("my_key")
        assert result is None

    @pytest.mark.asyncio
    async def test_set_to_redis(self):
        redis = AsyncMock()
        redis.set = AsyncMock(return_value=True)
        fb = RedisFallback(redis=redis)

        result = await fb.set("key", "value", ex=60)
        assert result is True
        redis.set.assert_called_once_with("key", "value", ex=60)

    @pytest.mark.asyncio
    async def test_set_redis_down_returns_false(self):
        redis = AsyncMock()
        redis.set = AsyncMock(side_effect=ConnectionError("redis down"))
        fb = RedisFallback(redis=redis)

        result = await fb.set("key", "value")
        assert result is False

    @pytest.mark.asyncio
    async def test_publish_redis_down_returns_false(self):
        redis = AsyncMock()
        redis.publish = AsyncMock(side_effect=ConnectionError("redis down"))
        fb = RedisFallback(redis=redis)

        result = await fb.publish("channel", "msg")
        assert result is False

    @pytest.mark.asyncio
    async def test_publish_success(self):
        redis = AsyncMock()
        redis.publish = AsyncMock(return_value=1)
        fb = RedisFallback(redis=redis)

        result = await fb.publish("channel", "msg")
        assert result is True

    @pytest.mark.asyncio
    async def test_is_available_true(self):
        redis = AsyncMock()
        redis.ping = AsyncMock(return_value=True)
        fb = RedisFallback(redis=redis)

        assert await fb.is_available() is True

    @pytest.mark.asyncio
    async def test_is_available_false(self):
        redis = AsyncMock()
        redis.ping = AsyncMock(side_effect=ConnectionError("down"))
        fb = RedisFallback(redis=redis)

        assert await fb.is_available() is False
