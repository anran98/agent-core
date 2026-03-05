"""Memory tools exposed to the agent."""

from agent_core.memory.models import Memory
from agent_core.memory.store import MemoryStore
from agent_core.tools.registry import ToolDefinition, ToolRegistry

_memory_store: MemoryStore | None = None


def set_memory_store(store: MemoryStore):
    global _memory_store
    _memory_store = store


async def remember_handler(content: str, category: str = "fact", scope: str = "user", owner_id: str = "", process_id: str | None = None) -> dict:
    if not _memory_store:
        return {"error": "Memory store not initialized", "is_error": True}
    memory = Memory(content=content, category=category, scope=scope, owner_id=owner_id, source="agent", process_id=process_id)
    saved = await _memory_store.remember(memory)
    return {"memory_id": saved.id, "content": saved.content, "scope": saved.scope}


async def recall_handler(query: str, user_id: str = "", team_id: str | None = None) -> dict:
    if not _memory_store:
        return {"error": "Memory store not initialized", "is_error": True}
    memories = await _memory_store.recall(query, user_id=user_id, team_id=team_id)
    return {"memories": [{"id": m.id, "content": m.content, "category": m.category, "scope": m.scope} for m in memories]}


async def forget_handler(memory_id: str) -> dict:
    if not _memory_store:
        return {"error": "Memory store not initialized", "is_error": True}
    success = await _memory_store.forget(memory_id)
    return {"forgotten": success, "memory_id": memory_id}


def register_memory_tools(registry: ToolRegistry):
    registry.register(
        ToolDefinition(
            name="remember",
            description="Save information to memory for future recall. Use for user preferences, learned facts, and useful patterns.",
            input_schema={
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "What to remember"},
                    "category": {"type": "string", "enum": ["preference", "fact", "rule", "learning"], "default": "fact"},
                    "scope": {"type": "string", "enum": ["user", "team", "global"], "default": "user"},
                    "owner_id": {"type": "string", "description": "User or team ID"},
                    "process_id": {"type": ["string", "null"], "description": "Source process ID"},
                },
                "required": ["content"],
            },
        ),
        remember_handler,
    )
    registry.register(
        ToolDefinition(
            name="recall",
            description="Search memory for relevant information based on a query.",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to search for"},
                    "user_id": {"type": "string"},
                    "team_id": {"type": ["string", "null"]},
                },
                "required": ["query"],
            },
        ),
        recall_handler,
    )
    registry.register(
        ToolDefinition(
            name="forget",
            description="Remove an inaccurate or outdated memory.",
            input_schema={
                "type": "object",
                "properties": {"memory_id": {"type": "string"}},
                "required": ["memory_id"],
            },
        ),
        forget_handler,
    )
