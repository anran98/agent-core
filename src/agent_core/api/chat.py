import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from agent_core.loop.engine import AgentContext, AgentLoop
from agent_core.loop.streaming import stream_agent_run
from agent_core.state.models import Message
from agent_core.state.repository import MessageRepository, ProcessRepository
from agent_core.tools.registry import ToolRegistry

router = APIRouter(tags=["chat"])

# These get set during app startup
_tool_registry: ToolRegistry | None = None


def set_tool_registry(registry: ToolRegistry):
    global _tool_registry
    _tool_registry = registry


BASE_SYSTEM_PROMPT = """You are an intelligent business operations assistant.
You help users accomplish tasks by using your available tools.
When given complex requests, break them down into steps and work through them systematically.
Be concise and action-oriented. Execute tasks, don't just describe them."""


class ChatRequest(BaseModel):
    message: str
    actor: str = "user"
    stream: bool = True


process_repo = ProcessRepository()
message_repo = MessageRepository()


@router.post("/processes/{process_id}/chat")
async def chat(process_id: str, req: ChatRequest):
    process = await process_repo.get(process_id)
    if not process:
        raise HTTPException(status_code=404, detail="Process not found")

    if not _tool_registry:
        raise HTTPException(status_code=500, detail="Tool registry not initialized")

    # Save user message
    await message_repo.append(
        Message(
            process_id=process_id,
            role="user",
            content=req.message,
            actor=req.actor,
        )
    )

    # Build messages from history
    recent = await message_repo.get_recent(process_id, limit=20)
    messages = []
    for msg in recent:
        messages.append({"role": msg.role, "content": msg.content})

    tools = _tool_registry.resolve()

    if req.stream:
        return EventSourceResponse(
            _stream_response(process_id, messages, tools, req.actor)
        )
    else:
        # Non-streaming response
        loop = AgentLoop(_tool_registry)
        context = AgentContext(
            process_id=process_id,
            system_prompt=BASE_SYSTEM_PROMPT,
            messages=messages,
            tools=tools,
        )
        result = await loop.run(context)

        # Save assistant response
        await message_repo.append(
            Message(
                process_id=process_id,
                role="assistant",
                content=result.response_text,
                actor="agent",
            )
        )

        return {
            "response": result.response_text,
            "tool_calls": result.tool_calls_made,
            "tokens": {
                "input": result.total_input_tokens,
                "output": result.total_output_tokens,
            },
        }


async def _stream_response(process_id, messages, tools, actor):
    """SSE event generator."""
    full_response = ""

    async for event in stream_agent_run(
        process_id=process_id,
        system_prompt=BASE_SYSTEM_PROMPT,
        messages=messages,
        tools=tools,
        tool_registry=_tool_registry,
    ):
        if event["type"] == "text_delta":
            full_response += event["text"]

        yield {"event": event["type"], "data": json.dumps(event, default=str)}

    # Save the full assistant response after streaming completes
    if full_response:
        await message_repo.append(
            Message(
                process_id=process_id,
                role="assistant",
                content=full_response,
                actor="agent",
            )
        )
