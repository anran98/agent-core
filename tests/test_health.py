"""Tests for enhanced health check."""

import pytest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

from agent_core.health import check_health, HealthStatus


def _mock_pool(fetchval_result=1, fail=False):
    """Create a mock pool with proper async context manager."""
    pool = MagicMock()
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=fetchval_result)

    @asynccontextmanager
    async def acquire():
        if fail:
            raise Exception("pg down")
        yield conn

    pool.acquire = acquire
    return pool


class TestHealthStatus:
    def test_healthy(self):
        status = HealthStatus(
            status="ok",
            version="1.0.0",
            postgres=True,
            redis=True,
            langfuse=True,
        )
        assert status.is_healthy is True

    def test_degraded_redis_down(self):
        status = HealthStatus(
            status="degraded",
            version="1.0.0",
            postgres=True,
            redis=False,
            langfuse=True,
        )
        assert status.is_healthy is False

    def test_down_postgres_down(self):
        status = HealthStatus(
            status="down",
            version="1.0.0",
            postgres=False,
            redis=True,
            langfuse=True,
        )
        assert status.is_healthy is False


class TestCheckHealth:
    @pytest.mark.asyncio
    async def test_all_services_up(self):
        pool = _mock_pool()
        redis = AsyncMock()
        redis.ping = AsyncMock(return_value=True)
        langfuse = MagicMock()
        langfuse.auth_check = MagicMock(return_value=True)

        status = await check_health(pool=pool, redis=redis, langfuse=langfuse)
        assert status.status == "ok"
        assert status.postgres is True
        assert status.redis is True
        assert status.langfuse is True

    @pytest.mark.asyncio
    async def test_redis_down_degraded(self):
        pool = _mock_pool()
        redis = AsyncMock()
        redis.ping = AsyncMock(side_effect=ConnectionError("down"))

        status = await check_health(pool=pool, redis=redis, langfuse=None)
        assert status.status == "degraded"
        assert status.postgres is True
        assert status.redis is False

    @pytest.mark.asyncio
    async def test_postgres_down(self):
        pool = _mock_pool(fail=True)
        redis = AsyncMock()
        redis.ping = AsyncMock(return_value=True)

        status = await check_health(pool=pool, redis=redis, langfuse=None)
        assert status.status == "down"
        assert status.postgres is False
        assert status.redis is True

    @pytest.mark.asyncio
    async def test_all_services_down(self):
        pool = _mock_pool(fail=True)
        redis = AsyncMock()
        redis.ping = AsyncMock(side_effect=ConnectionError("down"))

        status = await check_health(pool=pool, redis=redis, langfuse=None)
        assert status.status == "down"
        assert status.postgres is False
        assert status.redis is False
