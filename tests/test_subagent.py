"""Tests for sub-agent spawning."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from agent_core.loop.engine import AgentContext, AgentResult
from agent_core.subagent.spawner import SubAgentSpawner, SubAgentConfig
from agent_core.tools.registry import ToolRegistry


class TestSubAgentConfig:
    def test_defaults(self):
        cfg = SubAgentConfig(role="researcher", task="find pricing")
        assert cfg.role == "researcher"
        assert cfg.task == "find pricing"
        assert cfg.model == ""
        assert cfg.tools == []
        assert cfg.max_turns == 10

    def test_custom(self):
        cfg = SubAgentConfig(
            role="analyst",
            task="compare vendors",
            model="claude-haiku-4-5-20251001",
            tools=["query_db", "recall"],
            max_turns=5,
        )
        assert cfg.model == "claude-haiku-4-5-20251001"
        assert cfg.tools == ["query_db", "recall"]
        assert cfg.max_turns == 5


class TestSubAgentSpawner:
    def setup_method(self):
        self.registry = ToolRegistry()

        # Register some dummy tools
        from agent_core.tools.registry import ToolDefinition

        async def dummy_handler(**kwargs):
            return {"result": "ok"}

        self.registry.register(
            ToolDefinition(
                name="query_db",
                description="Query the database",
                input_schema={"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]},
            ),
            dummy_handler,
        )
        self.registry.register(
            ToolDefinition(
                name="send_email",
                description="Send email",
                input_schema={"type": "object", "properties": {"to": {"type": "string"}}, "required": ["to"]},
            ),
            dummy_handler,
        )

    def test_build_system_prompt(self):
        spawner = SubAgentSpawner(tool_registry=self.registry)
        config = SubAgentConfig(role="researcher", task="find vendor pricing")

        prompt = spawner.build_system_prompt(config)
        assert "researcher" in prompt
        assert "find vendor pricing" in prompt

    def test_build_system_prompt_with_parent_context(self):
        spawner = SubAgentSpawner(tool_registry=self.registry)
        config = SubAgentConfig(
            role="analyst",
            task="compare options",
            parent_context="We are evaluating 3 vendors for office supplies.",
        )

        prompt = spawner.build_system_prompt(config)
        assert "analyst" in prompt
        assert "compare options" in prompt
        assert "office supplies" in prompt

    def test_scope_tools_filters(self):
        spawner = SubAgentSpawner(tool_registry=self.registry)
        config = SubAgentConfig(role="db_agent", task="query", tools=["query_db"])

        tools = spawner.scope_tools(config)
        assert len(tools) == 1
        assert tools[0]["name"] == "query_db"

    def test_scope_tools_all_when_empty(self):
        spawner = SubAgentSpawner(tool_registry=self.registry)
        config = SubAgentConfig(role="agent", task="do stuff", tools=[])

        tools = spawner.scope_tools(config)
        assert len(tools) == 2  # all registered tools

    def test_scope_tools_ignores_unknown(self):
        spawner = SubAgentSpawner(tool_registry=self.registry)
        config = SubAgentConfig(role="agent", task="task", tools=["query_db", "nonexistent_tool"])

        tools = spawner.scope_tools(config)
        assert len(tools) == 1
        assert tools[0]["name"] == "query_db"

    def test_build_context(self):
        spawner = SubAgentSpawner(tool_registry=self.registry)
        config = SubAgentConfig(
            role="researcher",
            task="find pricing for laptops",
            tools=["query_db"],
            model="claude-haiku-4-5-20251001",
        )

        ctx = spawner.build_context(config, process_id="proc-1")
        assert isinstance(ctx, AgentContext)
        assert ctx.process_id == "proc-1"
        assert ctx.model == "claude-haiku-4-5-20251001"
        assert len(ctx.tools) == 1
        assert ctx.messages[0]["role"] == "user"
        assert "find pricing for laptops" in ctx.messages[0]["content"]

    def test_build_context_default_model(self):
        spawner = SubAgentSpawner(tool_registry=self.registry)
        config = SubAgentConfig(role="agent", task="do stuff")

        ctx = spawner.build_context(config, process_id="proc-1")
        # Empty model string in config -> __post_init__ sets default_model
        from agent_core.config import settings
        assert ctx.model == settings.default_model

    @pytest.mark.asyncio
    async def test_spawn_runs_agent_loop(self):
        mock_loop = AsyncMock()
        mock_result = AgentResult(
            response_text="Found 3 vendors with competitive pricing.",
            tool_calls_made=[],
            stop_reason="end_turn",
            total_input_tokens=200,
            total_output_tokens=100,
        )
        mock_loop.run = AsyncMock(return_value=mock_result)

        spawner = SubAgentSpawner(tool_registry=self.registry, agent_loop=mock_loop)
        config = SubAgentConfig(role="researcher", task="find vendors")

        result = await spawner.spawn(config, process_id="proc-1")

        assert result["response"] == "Found 3 vendors with competitive pricing."
        assert result["tool_calls"] == 0
        assert result["tokens"]["input"] == 200
        assert result["tokens"]["output"] == 100
        mock_loop.run.assert_called_once()

    @pytest.mark.asyncio
    async def test_spawn_captures_errors(self):
        mock_loop = AsyncMock()
        mock_loop.run = AsyncMock(side_effect=Exception("API error"))

        spawner = SubAgentSpawner(tool_registry=self.registry, agent_loop=mock_loop)
        config = SubAgentConfig(role="agent", task="fail")

        result = await spawner.spawn(config, process_id="proc-1")

        assert result["is_error"] is True
        assert "API error" in result["error"]


class TestSpawnSubAgentTool:
    def test_tool_registration(self):
        from agent_core.subagent.spawner import register_subagent_tools

        registry = ToolRegistry()
        spawner = SubAgentSpawner(tool_registry=registry)
        register_subagent_tools(registry, spawner)

        tool_names = registry.tool_names
        assert "spawn_sub_agent" in tool_names

    def test_tool_schema(self):
        from agent_core.subagent.spawner import register_subagent_tools

        registry = ToolRegistry()
        spawner = SubAgentSpawner(tool_registry=registry)
        register_subagent_tools(registry, spawner)

        tools = registry.resolve()
        spawn_tool = next(t for t in tools if t["name"] == "spawn_sub_agent")
        props = spawn_tool["input_schema"]["properties"]
        assert "role" in props
        assert "task" in props
        assert "tools" in props
        assert "model" in props
