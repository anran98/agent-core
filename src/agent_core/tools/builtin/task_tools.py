"""Task management tools exposed to the agent."""

from agent_core.tasks.models import Task
from agent_core.tasks.repository import TaskRepository
from agent_core.tools.registry import ToolDefinition, ToolRegistry

_task_repo: TaskRepository | None = None


def set_task_repo(repo: TaskRepository):
    global _task_repo
    _task_repo = repo


async def create_task_handler(
    title: str,
    process_id: str,
    parent_id: str | None = None,
    status: str = "todo",
    description: str | None = None,
) -> dict:
    if not _task_repo:
        return {"error": "Task repository not initialized", "is_error": True}
    task = Task(
        process_id=process_id,
        parent_id=parent_id,
        title=title,
        status=status,
        note=description,
    )
    created = await _task_repo.create(task)
    return {"task_id": created.id, "title": created.title, "status": created.status}


async def update_task_handler(
    task_id: str,
    status: str | None = None,
    note: str | None = None,
) -> dict:
    if not _task_repo:
        return {"error": "Task repository not initialized", "is_error": True}
    updated = await _task_repo.update(task_id, status=status, note=note)
    if not updated:
        return {"error": f"Task {task_id} not found", "is_error": True}
    return {"task_id": updated.id, "title": updated.title, "status": updated.status, "note": updated.note}


async def list_tasks_handler(process_id: str) -> dict:
    if not _task_repo:
        return {"error": "Task repository not initialized", "is_error": True}
    tasks = await _task_repo.list_by_process(process_id)
    return {
        "tasks": [
            {"id": t.id, "title": t.title, "status": t.status, "note": t.note, "parent_id": t.parent_id}
            for t in tasks
        ]
    }


def register_task_tools(registry: ToolRegistry):
    registry.register(
        ToolDefinition(
            name="create_task",
            description="Create a task or subtask to track work. Use this to break down complex requests into steps.",
            input_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Short task title"},
                    "process_id": {"type": "string", "description": "The process this task belongs to"},
                    "parent_id": {"type": ["string", "null"], "description": "Parent task ID for subtasks"},
                    "status": {"type": "string", "enum": ["todo", "in_progress", "waiting", "done", "failed"], "default": "todo"},
                    "description": {"type": ["string", "null"], "description": "Optional description or notes"},
                },
                "required": ["title", "process_id"],
            },
        ),
        create_task_handler,
    )

    registry.register(
        ToolDefinition(
            name="update_task",
            description="Update a task's status and/or add a progress note.",
            input_schema={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string", "description": "The task ID to update"},
                    "status": {"type": ["string", "null"], "enum": ["todo", "in_progress", "waiting", "done", "failed", None]},
                    "note": {"type": ["string", "null"], "description": "Progress note or result summary"},
                },
                "required": ["task_id"],
            },
        ),
        update_task_handler,
    )

    registry.register(
        ToolDefinition(
            name="list_tasks",
            description="List all tasks for a process.",
            input_schema={
                "type": "object",
                "properties": {
                    "process_id": {"type": "string", "description": "The process to list tasks for"},
                },
                "required": ["process_id"],
            },
        ),
        list_tasks_handler,
    )
