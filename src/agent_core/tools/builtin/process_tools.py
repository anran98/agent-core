"""Process management tools exposed to the agent."""

import contextvars
from typing import Any

from agent_core.state.repository import ProcessRepository
from agent_core.tools.registry import ToolDefinition, ToolRegistry

_process_repo: ProcessRepository | None = None
_current_process_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "_current_process_id", default=None
)


def set_process_repo(repo: ProcessRepository):
    global _process_repo
    _process_repo = repo


def set_current_process_id(process_id: str | None):
    _current_process_id.set(process_id)


async def set_waiting_handler(
    event_type: str,
    timeout_minutes: int | None = None,
    notify_user: bool = False,
) -> dict[str, Any]:
    if not _process_repo:
        return {"error": "Process repository not initialized", "is_error": True}
    pid = _current_process_id.get()
    if not pid:
        return {"error": "No current process context", "is_error": True}

    waiting_for: dict[str, Any] = {"event": event_type}
    if timeout_minutes is not None:
        waiting_for["timeout_minutes"] = timeout_minutes

    await _process_repo.update_waiting_for(pid, waiting_for)

    return {"status": "waiting", "waiting_for": event_type}


async def update_process_data_handler(key: str, value: Any) -> dict[str, Any]:
    if not _process_repo:
        return {"error": "Process repository not initialized", "is_error": True}
    pid = _current_process_id.get()
    if not pid:
        return {"error": "No current process context", "is_error": True}

    await _process_repo.update_data(pid, key, value)
    return {"updated_key": key}


def register_process_tools(registry: ToolRegistry):
    registry.register(
        ToolDefinition(
            name="set_waiting",
            description="Set the current process to waiting state for a specific event. The agent will be woken up when the event arrives.",
            input_schema={
                "type": "object",
                "properties": {
                    "event_type": {"type": "string", "description": "Type of event to wait for (e.g., 'approval', 'payment_confirmed')"},
                    "timeout_minutes": {"type": ["integer", "null"], "description": "Optional timeout in minutes"},
                    "notify_user": {"type": "boolean", "default": False, "description": "Whether to notify the user"},
                },
                "required": ["event_type"],
            },
        ),
        set_waiting_handler,
    )
    registry.register(
        ToolDefinition(
            name="update_process_data",
            description="Update a key-value pair in the current process data. Merges with existing data.",
            input_schema={
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "Data key to update"},
                    "value": {"description": "Value to set (any JSON type)"},
                },
                "required": ["key", "value"],
            },
        ),
        update_process_data_handler,
    )
