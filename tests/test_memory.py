"""Tests for memory models and tools (unit tests, no DB)."""

import pytest
from unittest.mock import AsyncMock, patch

from agent_core.memory.models import Memory
from agent_core.memory.tools import (
    forget_handler,
    recall_handler,
    register_memory_tools,
    remember_handler,
    set_memory_store,
)
from agent_core.memory.store import MemoryStore
from agent_core.tools.registry import ToolRegistry


class TestMemoryModel:
    def test_defaults(self):
        m = Memory(content="User likes vendor A")
        assert m.scope == "user"
        assert m.source == "agent"
        assert m.active is True
        assert m.access_count == 0

    def test_all_fields(self):
        m = Memory(
            id="m1", scope="team", owner_id="team1",
            content="Budget limit 100K", category="rule",
            source="user", process_id="p1",
        )
        assert m.scope == "team"
        assert m.category == "rule"


class TestMemoryToolRegistration:
    def test_registers_three_tools(self):
        registry = ToolRegistry()
        register_memory_tools(registry)
        names = registry.tool_names
        assert "remember" in names
        assert "recall" in names
        assert "forget" in names


class TestRememberHandler:
    @pytest.mark.asyncio
    async def test_remember(self):
        mock_store = AsyncMock(spec=MemoryStore)
        saved = Memory(id="m-1", content="Prefers vendor A", scope="user", owner_id="u1")
        mock_store.remember.return_value = saved

        set_memory_store(mock_store)
        result = await remember_handler(content="Prefers vendor A", owner_id="u1")

        assert result["memory_id"] == "m-1"
        assert result["content"] == "Prefers vendor A"
        mock_store.remember.assert_called_once()

    @pytest.mark.asyncio
    async def test_remember_no_store(self):
        set_memory_store(None)
        result = await remember_handler(content="test")
        assert result["is_error"] is True


class TestRecallHandler:
    @pytest.mark.asyncio
    async def test_recall(self):
        mock_store = AsyncMock(spec=MemoryStore)
        mock_store.recall.return_value = [
            Memory(id="m-1", content="Prefers vendor A", category="preference", scope="user"),
            Memory(id="m-2", content="Budget is 100K", category="fact", scope="global"),
        ]

        set_memory_store(mock_store)
        result = await recall_handler(query="vendor", user_id="u1")

        assert len(result["memories"]) == 2
        assert result["memories"][0]["content"] == "Prefers vendor A"

    @pytest.mark.asyncio
    async def test_recall_empty(self):
        mock_store = AsyncMock(spec=MemoryStore)
        mock_store.recall.return_value = []

        set_memory_store(mock_store)
        result = await recall_handler(query="nonexistent", user_id="u1")
        assert result["memories"] == []


class TestForgetHandler:
    @pytest.mark.asyncio
    async def test_forget(self):
        mock_store = AsyncMock(spec=MemoryStore)
        mock_store.forget.return_value = True

        set_memory_store(mock_store)
        result = await forget_handler(memory_id="m-1")
        assert result["forgotten"] is True

    @pytest.mark.asyncio
    async def test_forget_nonexistent(self):
        mock_store = AsyncMock(spec=MemoryStore)
        mock_store.forget.return_value = False

        set_memory_store(mock_store)
        result = await forget_handler(memory_id="m-999")
        assert result["forgotten"] is False
