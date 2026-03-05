"""Event handler that wakes a sleeping agent when a matching event arrives."""

import json
import logging

from agent_core.context.builder import ContextBuilder
from agent_core.events.bus import Event, EventBus
from agent_core.loop.engine import AgentContext, AgentLoop
from agent_core.state.models import Message
from agent_core.state.repository import MessageRepository, ProcessRepository
from agent_core.tasks.repository import TaskRepository
from agent_core.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


class AgentWakeHandler:
    def __init__(
        self,
        tool_registry: ToolRegistry,
        process_repo: ProcessRepository,
        message_repo: MessageRepository,
        event_bus: EventBus,
        context_builder: ContextBuilder | None = None,
        guardrail_engine=None,
        permission_manager=None,
        audit_logger=None,
    ):
        self.tool_registry = tool_registry
        self.process_repo = process_repo
        self.message_repo = message_repo
        self.event_bus = event_bus
        self.context_builder = context_builder
        self.guardrail_engine = guardrail_engine
        self.permission_manager = permission_manager
        self.audit_logger = audit_logger
        self._task_repo = TaskRepository()

    async def handle(self, event: Event):
        # 1. Load process
        process = await self.process_repo.get(event.process_id)
        if not process:
            logger.warning(f"Event for unknown process: {event.process_id}")
            if event.id:
                await self.event_bus.mark_handled(event.id, error="process not found")
            return

        # 2. Check if process is waiting for this event type
        if process.status != "waiting":
            logger.debug(f"Process {event.process_id} not waiting (status={process.status})")
            if event.id:
                await self.event_bus.mark_handled(event.id)
            return

        if process.waiting_for and process.waiting_for.get("event") != event.type:
            logger.debug(f"Process {event.process_id} waiting for {process.waiting_for.get('event')}, got {event.type}")
            if event.id:
                await self.event_bus.mark_handled(event.id)
            return

        # 3. Clear waiting state, set active
        await self.process_repo.update_waiting_for(event.process_id, None)
        await self.process_repo.update_status(event.process_id, "active")

        # 4. Load recent messages
        recent = await self.message_repo.get_recent(event.process_id, limit=20)
        messages = [{"role": msg.role, "content": msg.content} for msg in recent]

        # 5. Inject event as a system-like user message
        event_msg = f"[Event received: type={event.type}, source={event.source}, payload={json.dumps(event.payload)}]"
        await self.message_repo.append(
            Message(process_id=event.process_id, role="user", content=event_msg, actor="system")
        )
        messages.append({"role": "user", "content": event_msg})

        # 6. Build context and run agent loop
        if not self.context_builder:
            raise RuntimeError("ContextBuilder not wired — this is a configuration bug")
        tasks = await self._task_repo.list_by_process(event.process_id)
        system_prompt = self.context_builder.build_system_prompt(
            process=process,
            user_input=event_msg,
            tasks=tasks or None,
        )
        tools = self.context_builder.build_tools(user_input=event_msg)

        loop = AgentLoop(
            self.tool_registry,
            guardrail_engine=self.guardrail_engine,
            permission_manager=self.permission_manager,
            audit_logger=self.audit_logger,
        )
        context = AgentContext(
            process_id=event.process_id,
            system_prompt=system_prompt,
            messages=messages,
            tools=tools,
        )

        try:
            result = await loop.run(context)

            # 7. Save assistant response
            if result.response_text:
                await self.message_repo.append(
                    Message(
                        process_id=event.process_id,
                        role="assistant",
                        content=result.response_text,
                        actor="agent",
                    )
                )

            if event.id:
                await self.event_bus.mark_handled(event.id)

            logger.info(f"Agent woke for process {event.process_id}, event {event.type}")

        except Exception as e:
            logger.error(f"Agent wake failed for {event.process_id}: {e}")
            if event.id:
                await self.event_bus.mark_handled(event.id, error=str(e))
