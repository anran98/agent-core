"""Sub-agent spawning: focused, scoped agent loops for subtask delegation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TYPE_CHECKING

from agent_core.loop.engine import AgentContext, AgentResult
from agent_core.tools.registry import ToolDefinition, ToolRegistry

if TYPE_CHECKING:
    from agent_core.context.builder import ContextBuilder


@dataclass
class SubAgentConfig:
    """Configuration for spawning a sub-agent."""

    role: str
    task: str
    model: str = ""
    tools: list[str] = field(default_factory=list)
    max_turns: int = 10
    parent_context: str = ""


class SubAgentSpawner:
    """Builds and runs scoped sub-agent loops."""

    def __init__(self, tool_registry: ToolRegistry, agent_loop: Any = None, context_builder: ContextBuilder | None = None):
        self.tool_registry = tool_registry
        self.agent_loop = agent_loop
        self.context_builder = context_builder

    def build_system_prompt(self, config: SubAgentConfig) -> str:
        if self.context_builder:
            return self.context_builder.build_system_prompt(user_input=config.task)
        prompt = (
            f"You are a focused sub-agent with the role: {config.role}.\n"
            f"Your task: {config.task}\n"
            f"Stay focused on this task. Do not deviate."
        )
        if config.parent_context:
            prompt += f"\n\nContext from parent agent:\n{config.parent_context}"
        return prompt

    def scope_tools(self, config: SubAgentConfig) -> list[dict[str, Any]]:
        all_tools = self.tool_registry.resolve()
        if not config.tools:
            return all_tools
        return [t for t in all_tools if t["name"] in config.tools]

    def build_context(self, config: SubAgentConfig, process_id: str) -> AgentContext:
        system_prompt = self.build_system_prompt(config)
        tools = self.scope_tools(config)
        messages = [{"role": "user", "content": config.task}]
        ctx = AgentContext(
            process_id=process_id,
            system_prompt=system_prompt,
            messages=messages,
            tools=tools,
            model=config.model,
        )
        return ctx

    async def spawn(self, config: SubAgentConfig, process_id: str) -> dict[str, Any]:
        context = self.build_context(config, process_id)
        try:
            result: AgentResult = await self.agent_loop.run(context)
            return {
                "response": result.response_text,
                "tool_calls": len(result.tool_calls_made),
                "tokens": {
                    "input": result.total_input_tokens,
                    "output": result.total_output_tokens,
                },
            }
        except Exception as e:
            return {
                "is_error": True,
                "error": str(e),
            }


def register_subagent_tools(registry: ToolRegistry, spawner: SubAgentSpawner):
    """Register the spawn_sub_agent tool."""

    async def spawn_handler(
        role: str,
        task: str,
        tools: list[str] | None = None,
        model: str = "",
        process_id: str = "",
    ) -> dict[str, Any]:
        config = SubAgentConfig(
            role=role,
            task=task,
            model=model,
            tools=tools or [],
        )
        return await spawner.spawn(config, process_id=process_id)

    registry.register(
        ToolDefinition(
            name="spawn_sub_agent",
            description=(
                "Spawn a focused sub-agent to handle a specific subtask. "
                "The sub-agent runs its own agent loop with scoped tools and returns the result."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "role": {
                        "type": "string",
                        "description": "Persona for the sub-agent (e.g. 'researcher', 'analyst').",
                    },
                    "task": {
                        "type": "string",
                        "description": "The specific task for the sub-agent to accomplish.",
                    },
                    "tools": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Scoped tool names the sub-agent may use. Empty = all tools.",
                    },
                    "model": {
                        "type": "string",
                        "description": "Optional model override (e.g. cheaper model for simple subtasks).",
                    },
                    "process_id": {
                        "type": "string",
                        "description": "Process ID for the sub-agent context.",
                    },
                },
                "required": ["role", "task"],
            },
        ),
        spawn_handler,
    )
