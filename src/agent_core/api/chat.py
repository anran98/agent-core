import json
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from agent_core.context.builder import ContextBuilder
from agent_core.loop.engine import AgentContext, AgentLoop
from agent_core.loop.streaming import stream_agent_run
from agent_core.state.models import Message
from agent_core.state.repository import MessageRepository, ProcessRepository
from agent_core.tasks.repository import TaskRepository
from agent_core.tools.builtin.process_tools import set_current_process_id
from agent_core.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    message: str
    actor: str = "user"
    stream: bool = True


async def _build_context(request: Request, process_id: str, process, user_input: str, messages: list):
    """Assemble full agent context using ContextBuilder + ModelRouter."""
    ctx_builder: ContextBuilder | None = getattr(request.app.state, "context_builder", None)
    model_router = getattr(request.app.state, "model_router", None)
    memory_store = getattr(request.app.state, "memory_store", None)

    task_repo: TaskRepository = getattr(request.app.state, "task_repo", None) or TaskRepository()

    # Load tasks for this process
    tasks = await task_repo.list_by_process(process_id)

    # Auto-recall relevant memories
    mem_strings: list[str] | None = None
    if memory_store and process:
        try:
            memories = await memory_store.recall(user_input, user_id=process.created_by)
            if memories:
                mem_strings = [m.content for m in memories[:5]]
        except Exception:
            logger.warning("Memory recall failed", exc_info=True)

    # Build system prompt via ContextBuilder
    if not ctx_builder:
        raise RuntimeError("ContextBuilder not wired — this is a configuration bug")

    system_prompt = ctx_builder.build_system_prompt(
        process=process,
        user_input=user_input,
        tasks=tasks or None,
        memories=mem_strings,
    )
    # Resolve user role
    user_role = ""
    if process:
        user_role = process.created_by  # TODO: resolve actual role from users table

    permission_manager = getattr(request.app.state, "permission_manager", None)
    tools = ctx_builder.build_tools(
        user_input=user_input,
        permission_manager=permission_manager,
        user_role=user_role,
    )

    # Route model
    model = ""
    if model_router:
        choice = model_router.route(user_input, tool_count=len(tools))
        model = choice.model

    return system_prompt, tools, model, user_role


@router.post("/processes/{process_id}/chat")
async def chat(process_id: str, req: ChatRequest, request: Request):
    process_repo: ProcessRepository = getattr(request.app.state, "process_repo", None) or ProcessRepository()
    message_repo: MessageRepository = getattr(request.app.state, "message_repo", None) or MessageRepository()

    process = await process_repo.get(process_id)
    if not process:
        raise HTTPException(status_code=404, detail="Process not found")

    tool_registry: ToolRegistry | None = getattr(request.app.state, "tool_registry", None)
    if not tool_registry:
        raise HTTPException(status_code=500, detail="Tool registry not initialized")

    # Set process context for process tools
    set_current_process_id(process_id)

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
    messages = [{"role": msg.role, "content": msg.content} for msg in recent]

    # Assemble context
    system_prompt, tools, model, user_role = await _build_context(
        request, process_id, process, req.message, messages
    )

    guardrail_engine = getattr(request.app.state, "guardrail_engine", None)
    permission_manager = getattr(request.app.state, "permission_manager", None)
    audit_logger = getattr(request.app.state, "audit_logger", None)

    if req.stream:
        return EventSourceResponse(
            _stream_response(
                process_id, messages, tools, req.actor, system_prompt, model,
                tool_registry=tool_registry,
                guardrail_engine=guardrail_engine,
                permission_manager=permission_manager,
                audit_logger=audit_logger,
                user_role=user_role,
                message_repo=message_repo,
            )
        )
    else:
        loop = AgentLoop(
            tool_registry,
            guardrail_engine=guardrail_engine,
            permission_manager=permission_manager,
            audit_logger=audit_logger,
        )
        context = AgentContext(
            process_id=process_id,
            system_prompt=system_prompt,
            messages=messages,
            tools=tools,
            model=model,
            user_role=user_role,
        )
        result = await loop.run(context)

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


async def _stream_response(
    process_id, messages, tools, actor, system_prompt, model="",
    *, tool_registry=None, guardrail_engine=None, permission_manager=None,
    audit_logger=None, user_role="", message_repo=None,
):
    """SSE event generator."""
    if message_repo is None:
        message_repo = MessageRepository()
    full_response = ""

    async for event in stream_agent_run(
        process_id=process_id,
        system_prompt=system_prompt,
        messages=messages,
        tools=tools,
        tool_registry=tool_registry,
        model=model or None,
        guardrail_engine=guardrail_engine,
        permission_manager=permission_manager,
        audit_logger=audit_logger,
        user_role=user_role,
    ):
        if event["type"] == "text_delta":
            full_response += event["text"]

        yield {"event": event["type"], "data": json.dumps(event, default=str)}

    if full_response:
        await message_repo.append(
            Message(
                process_id=process_id,
                role="assistant",
                content=full_response,
                actor="agent",
            )
        )
