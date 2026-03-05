"""FastAPI application entry point - full v1.0 wiring."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request

from agent_core.api.chat import router as chat_router, set_tool_registry
from agent_core.api.processes import router as processes_router
from agent_core.api.tasks import router as tasks_router
from agent_core.api.webhooks import router as webhooks_router
from agent_core.config import settings
from agent_core.db import close_pool, get_pool
from agent_core.files.handler import FileHandler, register_file_tools, set_file_handler
from agent_core.memory.store import MemoryStore
from agent_core.memory.tools import register_memory_tools, set_memory_store
from agent_core.notifications.service import LogChannel, NotificationService, register_notification_tools, set_notification_service
from agent_core.permissions.manager import PermissionManager
from agent_core.plugins.loader import PluginLoader
from agent_core.redis import close_redis, get_redis
from agent_core.skills.loader import SkillLoader
from agent_core.skills.registry import Skill, SkillRegistry
from agent_core.subagent.spawner import SubAgentSpawner, register_subagent_tools
from agent_core.tools.builtin.demo_tools import register_demo_tools
from agent_core.tools.builtin.task_tools import register_task_tools
from agent_core.tools.registry import ToolRegistry
from agent_core.health import check_health
from agent_core.resilience.fallback import RedisFallback
from agent_core.tracing import get_langfuse, shutdown_langfuse

PROJECT_ROOT = Path(__file__).parent.parent.parent


SQL_SCHEMA = """
CREATE TABLE IF NOT EXISTS processes (
    id            TEXT PRIMARY KEY,
    type          TEXT NOT NULL,
    title         TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'active',
    created_by    TEXT NOT NULL,
    data          JSONB NOT NULL DEFAULT '{}',
    conversation_summary TEXT,
    waiting_for   JSONB,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tasks (
    id            TEXT PRIMARY KEY,
    process_id    TEXT NOT NULL REFERENCES processes(id),
    parent_id     TEXT REFERENCES tasks(id),
    title         TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'todo',
    note          TEXT,
    sort_order    INT NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tasks_process ON tasks(process_id);

CREATE TABLE IF NOT EXISTS messages (
    id            BIGSERIAL PRIMARY KEY,
    process_id    TEXT NOT NULL REFERENCES processes(id),
    role          TEXT NOT NULL,
    content       JSONB NOT NULL,
    actor         TEXT,
    tool_name     TEXT,
    trace_id      TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_messages_process ON messages(process_id, created_at);

CREATE TABLE IF NOT EXISTS memories (
    id            TEXT PRIMARY KEY,
    scope         TEXT NOT NULL,
    owner_id      TEXT NOT NULL,
    content       TEXT NOT NULL,
    category      TEXT,
    embedding     TEXT,
    source        TEXT NOT NULL,
    process_id    TEXT,
    active        BOOLEAN DEFAULT true,
    expires_at    TIMESTAMPTZ,
    last_accessed TIMESTAMPTZ,
    access_count  INT DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_memories_scope ON memories(scope, owner_id) WHERE active;

CREATE TABLE IF NOT EXISTS events (
    id            BIGSERIAL PRIMARY KEY,
    process_id    TEXT REFERENCES processes(id),
    type          TEXT NOT NULL,
    source        TEXT NOT NULL,
    payload       JSONB NOT NULL DEFAULT '{}',
    handled       BOOLEAN NOT NULL DEFAULT false,
    handled_at    TIMESTAMPTZ,
    error         TEXT,
    retry_count   INT NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_events_unhandled ON events(handled, created_at) WHERE NOT handled;

CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    role          TEXT NOT NULL,
    team_id       TEXT,
    metadata      JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id            BIGSERIAL PRIMARY KEY,
    user_id       TEXT NOT NULL,
    agent_trace_id TEXT,
    action        TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id   TEXT NOT NULL,
    before_state  JSONB,
    after_state   JSONB,
    tool_input    JSONB,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS attachments (
    id            TEXT PRIMARY KEY,
    process_id    TEXT REFERENCES processes(id),
    filename      TEXT NOT NULL,
    mime_type     TEXT NOT NULL,
    storage_path  TEXT NOT NULL,
    extracted     JSONB,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    # -- Startup --
    pool = await get_pool()
    redis = await get_redis()

    # Create tables
    async with pool.acquire() as conn:
        await conn.execute(SQL_SCHEMA)

    # Tool registry
    tool_registry = ToolRegistry()
    register_demo_tools(tool_registry)
    register_task_tools(tool_registry)
    register_memory_tools(tool_registry)
    register_notification_tools(tool_registry)
    register_file_tools(tool_registry)
    subagent_spawner = SubAgentSpawner(tool_registry=tool_registry)
    register_subagent_tools(tool_registry, subagent_spawner)
    set_tool_registry(tool_registry)

    # Skill registry
    skill_registry = SkillRegistry()
    skills_dir = PROJECT_ROOT / "skills"
    loader = SkillLoader(skills_dir)
    for name, content in loader.load_all().items():
        triggers = []  # base skills have no triggers
        skill_registry.register(Skill(name=name, prompt=content, triggers=triggers))

    # Plugin loader
    plugins_dir = PROJECT_ROOT / "plugins"
    plugin_loader = PluginLoader(skill_registry)
    loaded_plugins = plugin_loader.load_all(plugins_dir)

    # Memory store
    memory_store = MemoryStore()
    set_memory_store(memory_store)

    # Notification service
    notif_svc = NotificationService()
    notif_svc.register_channel("log", LogChannel())
    set_notification_service(notif_svc)

    # File handler
    file_handler = FileHandler()
    set_file_handler(file_handler)

    # Permission manager
    perms_path = PROJECT_ROOT / "permissions" / "roles.yaml"
    _perm_mgr = PermissionManager(config_path=perms_path)

    # Redis fallback wrapper
    app.state.redis_fallback = RedisFallback(redis)
    app.state.pool = pool
    app.state.redis = redis

    plugin_names = [p.name for p in loaded_plugins]
    print(f"Agent Core v1.0 started | Tools: {tool_registry.tool_names} | Skills: {skill_registry.skill_names} | Plugins: {plugin_names}")

    yield

    # -- Shutdown --
    shutdown_langfuse()
    await close_redis()
    await close_pool()


app = FastAPI(
    title="Agent Core",
    version="1.0.0",
    description="Claude-Code-inspired agent harness for business operations",
    lifespan=lifespan,
)

app.include_router(processes_router)
app.include_router(chat_router)
app.include_router(tasks_router)
app.include_router(webhooks_router)


@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


@app.get("/health/detailed")
async def health_detailed(request: Request):
    pool = getattr(request.app.state, "pool", None)
    redis = getattr(request.app.state, "redis", None)
    try:
        langfuse = get_langfuse()
    except Exception:
        langfuse = None

    status = await check_health(pool=pool, redis=redis, langfuse=langfuse)
    return {
        "status": status.status,
        "version": status.version,
        "services": {
            "postgres": status.postgres,
            "redis": status.redis,
            "langfuse": status.langfuse,
        },
    }
