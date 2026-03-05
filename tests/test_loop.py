"""Tests for agent loop engine."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agent_core.loop.engine import AgentContext, AgentLoop, AgentResult
from agent_core.tools.registry import ToolRegistry
from agent_core.tools.builtin.demo_tools import register_demo_tools


class TestAgentContext:
    def test_default_model(self):
        ctx = AgentContext(
            process_id="test-1",
            system_prompt="You are helpful.",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
        )
        assert ctx.model != ""  # should use default from settings

    def test_custom_model(self):
        ctx = AgentContext(
            process_id="test-1",
            system_prompt="test",
            messages=[],
            tools=[],
            model="claude-haiku-4-5-20251001",
        )
        assert ctx.model == "claude-haiku-4-5-20251001"


class TestAgentResult:
    def test_defaults(self):
        result = AgentResult()
        assert result.response_text == ""
        assert result.tool_calls_made == []
        assert result.total_input_tokens == 0
        assert result.total_output_tokens == 0


class TestAgentLoop:
    @pytest.mark.asyncio
    async def test_simple_text_response(self, tool_registry, mock_anthropic_response, mock_langfuse):
        """Agent returns text without tool calls."""
        response = mock_anthropic_response(text="Hello user!")

        with patch("agent_core.loop.engine.get_langfuse", return_value=mock_langfuse):
            loop = AgentLoop(tool_registry)
            loop.client = AsyncMock()
            loop.client.messages.create.return_value = response

            context = AgentContext(
                process_id="test-1",
                system_prompt="Be helpful.",
                messages=[{"role": "user", "content": "hi"}],
                tools=tool_registry.resolve(),
            )
            result = await loop.run(context)

        assert result.response_text == "Hello user!"
        assert result.stop_reason == "end_turn"
        assert result.tool_calls_made == []
        assert result.total_input_tokens == 100
        assert result.total_output_tokens == 50

    @pytest.mark.asyncio
    async def test_tool_call_then_text(self, tool_registry, mock_anthropic_response, mock_langfuse):
        """Agent calls a tool, then responds with text."""
        # First response: tool call
        tool_response = mock_anthropic_response(
            text="",
            tool_uses=[{"id": "tu_1", "name": "echo", "input": {"message": "test"}}],
        )
        # Second response: text after tool result
        text_response = mock_anthropic_response(text="The echo said: test")

        with patch("agent_core.loop.engine.get_langfuse", return_value=mock_langfuse):
            loop = AgentLoop(tool_registry)
            loop.client = AsyncMock()
            loop.client.messages.create.side_effect = [tool_response, text_response]

            context = AgentContext(
                process_id="test-1",
                system_prompt="Be helpful.",
                messages=[{"role": "user", "content": "echo test"}],
                tools=tool_registry.resolve(),
            )
            result = await loop.run(context)

        assert "The echo said: test" in result.response_text
        assert len(result.tool_calls_made) == 1
        assert result.tool_calls_made[0]["name"] == "echo"
        assert result.total_input_tokens == 200  # two LLM calls
        assert result.total_output_tokens == 100

    @pytest.mark.asyncio
    async def test_multiple_tool_calls(self, tool_registry, mock_anthropic_response, mock_langfuse):
        """Agent calls multiple tools in one response."""
        tool_response = mock_anthropic_response(
            text="",
            tool_uses=[
                {"id": "tu_1", "name": "echo", "input": {"message": "first"}},
                {"id": "tu_2", "name": "get_current_time", "input": {}},
            ],
        )
        text_response = mock_anthropic_response(text="Done with both tools.")

        with patch("agent_core.loop.engine.get_langfuse", return_value=mock_langfuse):
            loop = AgentLoop(tool_registry)
            loop.client = AsyncMock()
            loop.client.messages.create.side_effect = [tool_response, text_response]

            context = AgentContext(
                process_id="test-1",
                system_prompt="Be helpful.",
                messages=[{"role": "user", "content": "do two things"}],
                tools=tool_registry.resolve(),
            )
            result = await loop.run(context)

        assert len(result.tool_calls_made) == 2
        assert result.tool_calls_made[0]["name"] == "echo"
        assert result.tool_calls_made[1]["name"] == "get_current_time"

    @pytest.mark.asyncio
    async def test_unknown_tool_handled(self, empty_registry, mock_anthropic_response, mock_langfuse):
        """Agent tries to call a tool that doesn't exist."""
        tool_response = mock_anthropic_response(
            text="",
            tool_uses=[{"id": "tu_1", "name": "nonexistent", "input": {}}],
        )
        text_response = mock_anthropic_response(text="Sorry, that tool failed.")

        with patch("agent_core.loop.engine.get_langfuse", return_value=mock_langfuse):
            loop = AgentLoop(empty_registry)
            loop.client = AsyncMock()
            loop.client.messages.create.side_effect = [tool_response, text_response]

            context = AgentContext(
                process_id="test-1",
                system_prompt="Be helpful.",
                messages=[{"role": "user", "content": "use nonexistent"}],
                tools=[],
            )
            result = await loop.run(context)

        assert len(result.tool_calls_made) == 1
        assert result.tool_calls_made[0]["output"]["is_error"] is True

    @pytest.mark.asyncio
    async def test_max_iterations_safety(self, tool_registry, mock_anthropic_response, mock_langfuse):
        """Agent loop stops after max iterations."""
        # Always return tool calls -> would loop forever without limit
        infinite_tool = mock_anthropic_response(
            text="",
            tool_uses=[{"id": "tu_1", "name": "echo", "input": {"message": "loop"}}],
        )

        with patch("agent_core.loop.engine.get_langfuse", return_value=mock_langfuse):
            with patch("agent_core.loop.engine.settings") as mock_settings:
                mock_settings.max_tool_calls_per_run = 3
                mock_settings.default_model = "claude-sonnet-4-6"
                mock_settings.max_tokens = 4096
                mock_settings.anthropic_api_key = "test"

                loop = AgentLoop(tool_registry)
                loop.client = AsyncMock()
                loop.client.messages.create.return_value = infinite_tool

                context = AgentContext(
                    process_id="test-1",
                    system_prompt="test",
                    messages=[{"role": "user", "content": "loop forever"}],
                    tools=tool_registry.resolve(),
                )
                result = await loop.run(context)

        # Should stop at max_iterations (3)
        assert len(result.tool_calls_made) == 3

    @pytest.mark.asyncio
    async def test_langfuse_trace_created(self, tool_registry, mock_anthropic_response, mock_langfuse):
        """Langfuse trace is created for each agent run."""
        response = mock_anthropic_response(text="traced response")

        with patch("agent_core.loop.engine.get_langfuse", return_value=mock_langfuse):
            loop = AgentLoop(tool_registry)
            loop.client = AsyncMock()
            loop.client.messages.create.return_value = response

            context = AgentContext(
                process_id="test-1",
                system_prompt="test",
                messages=[{"role": "user", "content": "hi"}],
                tools=[],
            )
            await loop.run(context)

        mock_langfuse.trace.assert_called_once()
        mock_langfuse.generation.assert_called_once()
