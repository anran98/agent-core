"""Shared test fixtures."""

import asyncio
import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Override settings before any imports
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/agent_core_test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/1")
os.environ.setdefault("LANGFUSE_PUBLIC_KEY", "test")
os.environ.setdefault("LANGFUSE_SECRET_KEY", "test")

from agent_core.tools.builtin.demo_tools import register_demo_tools
from agent_core.tools.registry import ToolRegistry


@pytest.fixture
def tool_registry():
    """A fresh tool registry with demo tools."""
    registry = ToolRegistry()
    register_demo_tools(registry)
    return registry


@pytest.fixture
def empty_registry():
    """An empty tool registry."""
    return ToolRegistry()


@pytest.fixture
def mock_anthropic_response():
    """Factory for mock Claude API responses."""

    def _make(text="Hello!", tool_uses=None, stop_reason="end_turn", input_tokens=100, output_tokens=50):
        response = MagicMock()
        response.stop_reason = stop_reason
        response.usage = MagicMock()
        response.usage.input_tokens = input_tokens
        response.usage.output_tokens = output_tokens

        content = []
        if text:
            text_block = MagicMock()
            text_block.type = "text"
            text_block.text = text
            content.append(text_block)

        if tool_uses:
            for tu in tool_uses:
                tool_block = MagicMock()
                tool_block.type = "tool_use"
                tool_block.id = tu.get("id", "tool_001")
                tool_block.name = tu["name"]
                tool_block.input = tu["input"]
                content.append(tool_block)
            response.stop_reason = "tool_use"

        response.content = content
        return response

    return _make


@pytest.fixture
def mock_langfuse():
    """Mock Langfuse client."""
    langfuse = MagicMock()
    trace = MagicMock()
    trace.id = "test-trace-id"
    langfuse.trace.return_value = trace

    generation = MagicMock()
    langfuse.generation.return_value = generation

    span = MagicMock()
    langfuse.span.return_value = span

    return langfuse
