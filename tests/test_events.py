"""Tests for event bus and process lock (unit tests, no Redis/DB)."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from agent_core.events.bus import Event, EventBus
from agent_core.events.lock import ProcessLock


class TestEvent:
    def test_defaults(self):
        e = Event(process_id="p1", type="approval", source="user:zhang")
        assert e.id is None
        assert e.payload == {}

    def test_with_payload(self):
        e = Event(process_id="p1", type="webhook", source="erp", payload={"decision": "approved"})
        assert e.payload["decision"] == "approved"


class TestProcessLock:
    @pytest.mark.asyncio
    async def test_acquire_and_release(self):
        redis = AsyncMock()
        redis.set.return_value = True
        redis.delete.return_value = 1

        lock = ProcessLock(redis, default_ttl=30)

        assert await lock.acquire("p1") is True
        redis.set.assert_called_once_with("lock:process:p1", "1", nx=True, ex=30)

        await lock.release("p1")
        redis.delete.assert_called_once_with("lock:process:p1")

    @pytest.mark.asyncio
    async def test_acquire_fails_if_locked(self):
        redis = AsyncMock()
        redis.set.return_value = False  # already locked

        lock = ProcessLock(redis)
        assert await lock.acquire("p1") is False

    @pytest.mark.asyncio
    async def test_extend(self):
        redis = AsyncMock()
        redis.expire.return_value = True

        lock = ProcessLock(redis, default_ttl=60)
        assert await lock.extend("p1") is True
        redis.expire.assert_called_once_with("lock:process:p1", 60)

    @pytest.mark.asyncio
    async def test_extend_custom_ttl(self):
        redis = AsyncMock()
        redis.expire.return_value = True

        lock = ProcessLock(redis)
        await lock.extend("p1", ttl=120)
        redis.expire.assert_called_once_with("lock:process:p1", 120)

    @pytest.mark.asyncio
    async def test_is_locked(self):
        redis = AsyncMock()
        redis.exists.return_value = 1
        lock = ProcessLock(redis)
        assert await lock.is_locked("p1") is True

        redis.exists.return_value = 0
        assert await lock.is_locked("p1") is False


class TestEventBus:
    @pytest.mark.asyncio
    async def test_emit_persists_and_broadcasts(self):
        redis = AsyncMock()
        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = {"id": 42}

        event = Event(process_id="p1", type="approval", source="user:li")

        with patch("agent_core.events.bus.get_conn") as mock_get_conn:
            mock_get_conn.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_conn.return_value.__aexit__ = AsyncMock(return_value=False)

            bus = EventBus(redis)
            event_id = await bus.emit(event)

        assert event_id == 42
        assert event.id == 42
        mock_conn.fetchrow.assert_called_once()
        redis.publish.assert_called_once()

    @pytest.mark.asyncio
    async def test_mark_handled(self):
        redis = AsyncMock()
        mock_conn = AsyncMock()

        with patch("agent_core.events.bus.get_conn") as mock_get_conn:
            mock_get_conn.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_conn.return_value.__aexit__ = AsyncMock(return_value=False)

            bus = EventBus(redis)
            await bus.mark_handled(42)

        mock_conn.execute.assert_called_once()
        args = mock_conn.execute.call_args[0]
        assert "handled = true" in args[0]

    def test_on_event_registers_handler(self):
        redis = AsyncMock()
        bus = EventBus(redis)

        handler = AsyncMock()
        bus.on_event(handler)

        assert handler in bus._handlers
