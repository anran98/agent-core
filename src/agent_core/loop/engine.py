"""Agent loop engine - the core execution cycle."""

import json
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

import anthropic

from agent_core.config import settings
from agent_core.tools.executor import ToolExecutor
from agent_core.tools.registry import ToolRegistry
from agent_core.tracing import get_langfuse


@dataclass
class AgentContext:
    """Everything the agent needs for one execution."""

    process_id: str
    system_prompt: str
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    model: str = ""
    trace_id: str | None = None
    user_role: str = ""

    def __post_init__(self):
        if not self.model:
            self.model = settings.default_model


@dataclass
class AgentResult:
    """Result of one agent run."""

    response_text: str = ""
    tool_calls_made: list[dict[str, Any]] = field(default_factory=list)
    stop_reason: str = ""
    total_input_tokens: int = 0
    total_output_tokens: int = 0


class AgentLoop:
    """The core agent execution loop.

    Pattern: user message -> Claude API -> tool calls -> feed results back -> repeat
    Until Claude returns end_turn (no more tool calls).
    """

    def __init__(self, tool_registry: ToolRegistry, guardrail_engine=None, permission_manager=None, audit_logger=None):
        self.client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.tool_registry = tool_registry
        self._guardrail_engine = guardrail_engine
        self._langfuse = get_langfuse()
        self.executor = ToolExecutor(
            tool_registry,
            langfuse=self._langfuse,
            guardrail_engine=guardrail_engine,
            permission_manager=permission_manager,
            audit_logger=audit_logger,
        )

    async def run(self, context: AgentContext) -> AgentResult:
        """Execute the agent loop to completion."""
        langfuse = self._langfuse
        trace = langfuse.trace(
            name="agent_run",
            input={"process_id": context.process_id, "messages": context.messages},
            metadata={"model": context.model, "tools": [t["name"] for t in context.tools]},
        )
        context.trace_id = trace.id

        # Reset stateful guardrails for this run
        if self._guardrail_engine and hasattr(self._guardrail_engine, "reset"):
            self._guardrail_engine.reset()

        result = AgentResult()
        messages = list(context.messages)
        iterations = 0
        max_iterations = settings.max_tool_calls_per_run

        while iterations < max_iterations:
            iterations += 1

            # Call Claude
            generation = langfuse.generation(
                trace_id=trace.id,
                name=f"llm_call_{iterations}",
                model=context.model,
                input={"messages": messages, "system": context.system_prompt[:200] + "..."},
            )

            response = await self.client.messages.create(
                model=context.model,
                max_tokens=settings.max_tokens,
                system=context.system_prompt,
                tools=context.tools,
                messages=messages,
            )

            generation.end(
                output={"stop_reason": response.stop_reason},
                usage={
                    "input": response.usage.input_tokens,
                    "output": response.usage.output_tokens,
                },
            )

            result.total_input_tokens += response.usage.input_tokens
            result.total_output_tokens += response.usage.output_tokens
            result.stop_reason = response.stop_reason

            # Collect assistant response
            assistant_content = []
            tool_uses = []

            for block in response.content:
                if block.type == "text":
                    result.response_text += block.text
                    assistant_content.append({"type": "text", "text": block.text})
                elif block.type == "tool_use":
                    tool_uses.append(block)
                    assistant_content.append(
                        {
                            "type": "tool_use",
                            "id": block.id,
                            "name": block.name,
                            "input": block.input,
                        }
                    )

            messages.append({"role": "assistant", "content": assistant_content})

            # If no tool calls, we're done
            if not tool_uses:
                break

            # Execute tool calls and feed results back
            tool_results = []
            for tool_use in tool_uses:
                exec_result = await self.executor.execute(
                    tool_use.name,
                    tool_use.input,
                    trace_id=trace.id,
                    user_role=context.user_role,
                )
                result.tool_calls_made.append(
                    {"name": tool_use.name, "input": tool_use.input, "output": exec_result}
                )
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tool_use.id,
                        "content": json.dumps(exec_result, default=str),
                    }
                )

            messages.append({"role": "user", "content": tool_results})

        trace.update(
            output={
                "response": result.response_text[:500],
                "tool_calls": len(result.tool_calls_made),
                "stop_reason": result.stop_reason,
            },
            usage={
                "input": result.total_input_tokens,
                "output": result.total_output_tokens,
            },
        )

        # Store final messages back into context for persistence
        context.messages = messages

        return result
