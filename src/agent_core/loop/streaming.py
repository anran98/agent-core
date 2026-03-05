"""SSE streaming support for agent responses."""

import json
from typing import Any, AsyncIterator

import anthropic

from agent_core.config import settings
from agent_core.tools.executor import ToolExecutor
from agent_core.tools.registry import ToolRegistry
from agent_core.tracing import get_langfuse


async def stream_agent_run(
    *,
    process_id: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    tool_registry: ToolRegistry,
    model: str | None = None,
    guardrail_engine=None,
    permission_manager=None,
    audit_logger=None,
    user_role: str = "",
    client: anthropic.AsyncAnthropic | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream agent execution as SSE events.

    Yields dicts with:
      {"type": "text_delta", "text": "..."}
      {"type": "tool_call", "name": "...", "input": {...}}
      {"type": "tool_result", "name": "...", "output": {...}}
      {"type": "done", "stop_reason": "..."}
      {"type": "error", "message": "..."}
    """
    if client is None:
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    # Reset stateful guardrails for this run
    if guardrail_engine and hasattr(guardrail_engine, "reset"):
        guardrail_engine.reset()

    executor = ToolExecutor(
        tool_registry,
        guardrail_engine=guardrail_engine,
        permission_manager=permission_manager,
        audit_logger=audit_logger,
    )
    langfuse = get_langfuse()
    model = model or settings.default_model

    trace = langfuse.trace(
        name="agent_run_stream",
        input={"process_id": process_id},
        metadata={"model": model, "streaming": True},
    )

    working_messages = list(messages)
    iterations = 0
    max_iterations = settings.max_tool_calls_per_run

    while iterations < max_iterations:
        iterations += 1

        generation = langfuse.generation(
            trace_id=trace.id,
            name=f"llm_call_{iterations}",
            model=model,
        )

        # Stream the response
        response_text = ""
        tool_uses: list[dict[str, Any]] = []
        input_tokens = 0
        output_tokens = 0

        async with client.messages.stream(
            model=model,
            max_tokens=settings.max_tokens,
            system=system_prompt,
            tools=tools,
            messages=working_messages,
        ) as stream:
            async for event in stream:
                if event.type == "content_block_start":
                    if hasattr(event.content_block, "type"):
                        if event.content_block.type == "tool_use":
                            tool_uses.append(
                                {
                                    "id": event.content_block.id,
                                    "name": event.content_block.name,
                                    "input_json": "",
                                }
                            )

                elif event.type == "content_block_delta":
                    if hasattr(event.delta, "text"):
                        response_text += event.delta.text
                        yield {"type": "text_delta", "text": event.delta.text}
                    elif hasattr(event.delta, "partial_json"):
                        if tool_uses:
                            tool_uses[-1]["input_json"] += event.delta.partial_json

            # Get final message for metadata
            final_message = stream.get_final_message()
            input_tokens = final_message.usage.input_tokens
            output_tokens = final_message.usage.output_tokens
            stop_reason = final_message.stop_reason

        generation.end(
            output={"stop_reason": stop_reason},
            usage={"input": input_tokens, "output": output_tokens},
        )

        # Build assistant content for message history
        assistant_content: list[dict[str, Any]] = []
        if response_text:
            assistant_content.append({"type": "text", "text": response_text})

        parsed_tool_uses = []
        for tu in tool_uses:
            parsed_input = json.loads(tu["input_json"]) if tu["input_json"] else {}
            assistant_content.append(
                {
                    "type": "tool_use",
                    "id": tu["id"],
                    "name": tu["name"],
                    "input": parsed_input,
                }
            )
            parsed_tool_uses.append(
                {"id": tu["id"], "name": tu["name"], "input": parsed_input}
            )

        working_messages.append({"role": "assistant", "content": assistant_content})

        # If no tool calls, we're done
        if not parsed_tool_uses:
            yield {"type": "done", "stop_reason": stop_reason}
            break

        # Execute tools and feed results back
        tool_results = []
        for tu in parsed_tool_uses:
            yield {"type": "tool_call", "name": tu["name"], "input": tu["input"]}

            exec_result = await executor.execute(
                tu["name"], tu["input"], trace_id=trace.id, user_role=user_role,
            )

            yield {"type": "tool_result", "name": tu["name"], "output": exec_result}

            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tu["id"],
                    "content": json.dumps(exec_result, default=str),
                }
            )

        working_messages.append({"role": "user", "content": tool_results})

    trace.update(output={"streaming": True, "iterations": iterations})
