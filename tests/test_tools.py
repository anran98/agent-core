"""Tests for tool registry and execution."""

import pytest

from agent_core.tools.builtin.demo_tools import register_demo_tools
from agent_core.tools.executor import ToolExecutor
from agent_core.tools.registry import ToolDefinition, ToolRegistry


def test_registry_register_and_resolve():
    registry = ToolRegistry()
    register_demo_tools(registry)

    tools = registry.resolve()
    assert len(tools) == 2
    names = [t["name"] for t in tools]
    assert "echo" in names
    assert "get_current_time" in names


def test_registry_unregister():
    registry = ToolRegistry()
    register_demo_tools(registry)
    assert "echo" in registry.tool_names

    registry.unregister("echo")
    assert "echo" not in registry.tool_names


@pytest.mark.asyncio
async def test_executor_echo():
    registry = ToolRegistry()
    register_demo_tools(registry)
    executor = ToolExecutor(registry)

    result = await executor.execute("echo", {"message": "hello"})
    assert result == {"result": "Echo: hello"}


@pytest.mark.asyncio
async def test_executor_unknown_tool():
    registry = ToolRegistry()
    executor = ToolExecutor(registry)

    result = await executor.execute("nonexistent", {})
    assert result["is_error"] is True
    assert "Unknown tool" in result["error"]


@pytest.mark.asyncio
async def test_executor_get_current_time():
    registry = ToolRegistry()
    register_demo_tools(registry)
    executor = ToolExecutor(registry)

    result = await executor.execute("get_current_time", {})
    assert "result" in result
    assert "T" in result["result"]  # ISO format contains T
