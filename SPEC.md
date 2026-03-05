# Agent Core - Project Specification

> Single source of truth. Every version must pass its acceptance criteria before moving on.

## Overview

A Claude-Code-inspired agent harness for business operations. One super agent that dynamically loads context, tools, and skills on demand. Not a workflow engine - the agent decides what to do.

**Core Philosophy**: Agent decides, not the developer's flowchart.

## Tech Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| LLM | Anthropic SDK (Claude) | Agent brain |
| API | FastAPI + Uvicorn | HTTP + SSE |
| DB | PostgreSQL + pgvector | Persistence + semantic search |
| Cache | Redis | Pub/sub, cache, locks, rate limiting |
| Observability | Langfuse | Traces, cost, evals |
| Models | Pydantic v2 | Data validation |
| Migrations | Alembic | DB schema management |
| Streaming | sse-starlette | Real-time output to frontend |

## Architecture

```
API Layer (FastAPI)
    |
Agent Runtime
    |
    +-- Loop Engine        : while tool_use -> execute -> feed back
    +-- Context Builder    : dynamic system prompt + messages assembly
    +-- Model Router       : Haiku / Sonnet / Opus based on task
    |
    +-- Core Services
    |   +-- Tools          : dynamic registry, execution, MCP support
    |   +-- Skills         : markdown prompts, auto-loaded by intent
    |   +-- Tasks          : agent-created task tracking
    |   +-- Memory         : pgvector semantic recall, scoped (user/team/global)
    |   +-- Permissions    : role-based tool access (allow/deny/confirm)
    |
    +-- Safety Layer
    |   +-- Guardrails     : amount limits, rate limits, business rules
    |   +-- Audit Trail    : every tool execution logged
    |   +-- Rate Limiting  : per-user, per-team via Redis
    |
    +-- Infrastructure
        +-- Events         : Redis pub/sub, webhook intake, cron triggers
        +-- State          : Postgres process/message persistence
        +-- Files          : document parsing, S3/MinIO storage
        +-- Notifications  : email, dingtalk, wechat, webhook
        +-- Plugins        : pluggable business modules

Storage:
    Postgres  = persistent state (processes, tasks, messages, memories, audit)
    Redis     = real-time layer (pub/sub, cache, locks, rate limits)
    Langfuse  = observability (traces, spans, evals, cost tracking)
```

## Project Structure

```
agent-core/
|-- pyproject.toml
|-- alembic.ini
|-- alembic/
|   +-- versions/
|-- src/
|   +-- agent_core/
|       |-- __init__.py
|       |-- main.py                 # FastAPI app entry
|       |-- config.py               # Settings via pydantic-settings
|       |-- db.py                   # asyncpg connection pool
|       |-- redis.py                # redis.asyncio connection
|       |-- tracing.py              # langfuse init + helpers
|       |
|       |-- loop/
|       |   |-- engine.py           # Agent loop (core)
|       |   +-- streaming.py        # SSE streaming
|       |
|       |-- tools/
|       |   |-- registry.py         # Tool registration + dynamic resolve
|       |   |-- executor.py         # Unified execution + error handling
|       |   +-- builtin/
|       |       +-- task_tools.py   # create_task, update_task, list_tasks
|       |
|       |-- state/
|       |   |-- models.py           # Process, Message pydantic models
|       |   +-- repository.py       # Postgres CRUD
|       |
|       |-- tasks/
|       |   |-- models.py           # Task pydantic model
|       |   +-- repository.py       # Tasks CRUD
|       |
|       |-- context/
|       |   +-- builder.py          # System prompt + messages assembly
|       |
|       |-- skills/
|       |   |-- registry.py         # Skill matching + loading
|       |   +-- loader.py           # Read .md files, cache to Redis
|       |
|       |-- memory/
|       |   |-- models.py           # Memory pydantic model
|       |   |-- store.py            # pgvector CRUD + semantic search
|       |   |-- embeddings.py       # Embedding generation
|       |   |-- cache.py            # Redis cache layer
|       |   +-- tools.py            # remember, recall, forget
|       |
|       |-- events/
|       |   |-- bus.py              # Redis pub/sub
|       |   |-- lock.py             # Distributed lock
|       |   +-- handlers.py         # Event -> wake agent
|       |
|       |-- permissions/
|       |   +-- manager.py          # Role-based allow/deny/confirm
|       |
|       |-- guardrails/
|       |   +-- engine.py           # Pre-execution checks
|       |
|       |-- audit/
|       |   +-- logger.py           # Auto-log every tool execution
|       |
|       |-- routing/
|       |   +-- model_router.py     # Task complexity -> model selection
|       |
|       |-- files/
|       |   +-- handler.py          # Document parsing, storage
|       |
|       |-- notifications/
|       |   +-- service.py          # Multi-channel notification
|       |
|       |-- plugins/
|       |   +-- loader.py           # Load plugin dirs
|       |
|       +-- api/
|           |-- chat.py             # POST /chat, SSE streaming
|           |-- tasks.py            # GET /tasks
|           |-- processes.py        # CRUD /processes
|           +-- webhooks.py         # POST /webhook
|
|-- skills/                         # Skill markdown files
|   |-- base_rules.md
|   +-- (business skills added later)
|
|-- permissions/
|   +-- roles.yaml                  # Role definitions
|
|-- plugins/                        # Business module plugins
|   +-- (added per business domain)
|
+-- tests/
    |-- test_loop.py
    |-- test_tools.py
    |-- test_state.py
    |-- test_tasks.py
    |-- test_context.py
    |-- test_memory.py
    +-- test_events.py
```

## Database Schema

### processes
| Column | Type | Description |
|--------|------|-------------|
| id | TEXT PK | "PO-2026-001" |
| type | TEXT NOT NULL | "procurement", "ap_review" |
| title | TEXT NOT NULL | Agent or user generated |
| status | TEXT NOT NULL DEFAULT 'active' | active / waiting / completed / failed |
| created_by | TEXT NOT NULL | user_id |
| data | JSONB DEFAULT '{}' | Business data, agent read/write |
| conversation_summary | TEXT | Compressed history |
| waiting_for | JSONB | Event the process is waiting for |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |

### tasks
| Column | Type | Description |
|--------|------|-------------|
| id | TEXT PK | UUID |
| process_id | TEXT FK -> processes | |
| parent_id | TEXT FK -> tasks | Sub-task support |
| title | TEXT NOT NULL | |
| status | TEXT DEFAULT 'todo' | todo / in_progress / waiting / done / failed |
| note | TEXT | Agent's progress note |
| sort_order | INT DEFAULT 0 | |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |

### messages
| Column | Type | Description |
|--------|------|-------------|
| id | BIGSERIAL PK | |
| process_id | TEXT FK -> processes | |
| role | TEXT NOT NULL | user / assistant / tool_use / tool_result |
| content | JSONB NOT NULL | Supports multimodal |
| actor | TEXT | "user:zhang" / "agent" / "system" |
| tool_name | TEXT | If tool call |
| trace_id | TEXT | Langfuse trace link |
| created_at | TIMESTAMPTZ | |

### memories
| Column | Type | Description |
|--------|------|-------------|
| id | TEXT PK | UUID |
| scope | TEXT NOT NULL | user / team / global |
| owner_id | TEXT NOT NULL | user_id / team_id / "global" |
| content | TEXT NOT NULL | The memory content |
| category | TEXT | preference / fact / rule / learning |
| embedding | vector(1024) | pgvector for semantic search |
| source | TEXT NOT NULL | agent / user / system |
| process_id | TEXT | Origin process (optional) |
| active | BOOLEAN DEFAULT true | |
| expires_at | TIMESTAMPTZ | |
| last_accessed | TIMESTAMPTZ | |
| access_count | INT DEFAULT 0 | |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |

### events
| Column | Type | Description |
|--------|------|-------------|
| id | BIGSERIAL PK | |
| process_id | TEXT FK -> processes | |
| type | TEXT NOT NULL | user_message / approval / timeout / webhook |
| source | TEXT NOT NULL | user:X / erp / cron / agent |
| payload | JSONB DEFAULT '{}' | |
| handled | BOOLEAN DEFAULT false | |
| handled_at | TIMESTAMPTZ | |
| error | TEXT | Error message if failed |
| retry_count | INT DEFAULT 0 | |
| created_at | TIMESTAMPTZ | |

### users
| Column | Type | Description |
|--------|------|-------------|
| id | TEXT PK | |
| name | TEXT NOT NULL | |
| role | TEXT NOT NULL | buyer / manager / finance |
| team_id | TEXT | |
| metadata | JSONB DEFAULT '{}' | |

### audit_logs
| Column | Type | Description |
|--------|------|-------------|
| id | BIGSERIAL PK | |
| user_id | TEXT NOT NULL | |
| agent_trace_id | TEXT | Langfuse trace |
| action | TEXT NOT NULL | create_po, approve, payment |
| resource_type | TEXT NOT NULL | purchase_order, invoice |
| resource_id | TEXT NOT NULL | |
| before_state | JSONB | |
| after_state | JSONB | |
| tool_input | JSONB | |
| created_at | TIMESTAMPTZ | |

### attachments
| Column | Type | Description |
|--------|------|-------------|
| id | TEXT PK | |
| process_id | TEXT FK -> processes | |
| filename | TEXT NOT NULL | |
| mime_type | TEXT NOT NULL | |
| storage_path | TEXT NOT NULL | S3/MinIO path |
| extracted | JSONB | Agent-extracted structured content |
| created_at | TIMESTAMPTZ | |

## Agent Tools (Built-in)

### Task Tools (agent self-management)
- `create_task(title, parent_id?, status?, description?)` -> Task
- `update_task(task_id, status, note?)` -> Task
- `list_tasks(process_id?)` -> list[Task]

### Memory Tools
- `remember(content, category, scope?)` -> Memory
- `recall(query)` -> list[Memory]
- `forget(memory_id)` -> void

### Notification Tools
- `notify(to, message, channel?, urgency?)` -> void

### File Tools
- `parse_document(attachment_id)` -> extracted data
- `generate_report(type, data, format?)` -> attachment

### Process Tools
- `set_waiting(event, timeout?, notify?)` -> void
- `update_process_data(key, value)` -> void

## Redis Usage

| Feature | Key Pattern | TTL |
|---------|-------------|-----|
| Event pub/sub | channel: `process:{id}` | - |
| Process lock | `lock:process:{id}` | 60s |
| Skill cache | `skill:{name}:{hash}` | 1h |
| Permission cache | `perm:{user_id}` | 1h |
| User memory cache | `memory:prefs:{user_id}` | 1h |
| Rate limit | `rate:{user_id}:{window}` | per window |
| SSE broadcast | channel: `sse:{process_id}` | - |

## Langfuse Integration

Every agent run = 1 Trace with nested Spans:
- `agent_run` (trace) -> `context_build` -> `llm_call_N` -> `tool_exec_N` -> `state_save`
- Track: model, tokens, cost, latency, tool calls, errors
- Auto-eval dimensions: task_completion, accuracy, efficiency, hallucination

## Model Router

| Intent | Model | Rationale |
|--------|-------|-----------|
| query, status_check | Haiku | Fast, cheap |
| create, update, standard_flow | Sonnet | Balanced |
| complex decision, exception handling, multi-step reasoning | Opus | Maximum capability |

## Guardrails

- Max amount per tool call (configurable per tool)
- Max tool calls per agent run (default: 50)
- Sensitive operations require user confirmation
- Business rule hard blocks (e.g., blacklisted vendors)
- All checks run BEFORE tool execution

## Plugin Structure

```
plugins/{module_name}/
|-- plugin.yaml             # Metadata: name, version, description
|-- skills/                 # Module-specific skills (.md)
|-- tools/                  # Module-specific tools (.py)
|-- guardrails.yaml         # Module-level safety rules
+-- permissions.yaml        # Module-level role config
```

Loading: `PluginLoader` reads plugin.yaml -> registers skills, tools, guardrails, permissions into core registries.

## Version Plan & Acceptance Criteria

### v0.1 - Core Loop (CAN TALK, CAN USE TOOLS)
**Scope**: loop/ + tools/ + state/ + api/chat.py + tracing.py

**Deliverables**:
- [ ] FastAPI app boots, connects to Postgres + Redis + Langfuse
- [ ] POST /processes -> create a process
- [ ] POST /processes/{id}/chat -> send message, get SSE response
- [ ] GET /processes/{id} -> get process state
- [ ] Agent loop: user message -> Claude API -> tool calls -> result
- [ ] Tool registry with at least 1 demo tool (e.g., echo tool)
- [ ] Messages persisted to Postgres
- [ ] Every agent run produces a Langfuse trace with spans
- [ ] Streaming SSE output to client

**Acceptance Test**:
```
1. Create a process
2. Send "hello, what tools do you have?"
3. Agent responds via SSE stream
4. Send "use the echo tool to say hello"
5. Agent calls echo tool, returns result
6. Messages saved in DB
7. Trace visible in Langfuse dashboard
```

### v0.2 - Tasks (AGENT WRITES ITS OWN TASKS)
**Scope**: tasks/ + tools/builtin/task_tools.py

**Deliverables**:
- [ ] tasks table in Postgres
- [ ] create_task, update_task, list_tasks tools injected into agent
- [ ] GET /processes/{id}/tasks API
- [ ] Agent creates subtasks when given complex requests
- [ ] Task status updates reflected in API response

**Acceptance Test**:
```
1. Send "help me review this month's pending invoices"
2. Agent creates multiple subtasks (query, check, summarize, etc.)
3. Agent updates task status as it works through them
4. GET /tasks returns the full task tree with statuses
```

### v0.3 - Skills + Context (DYNAMIC ABILITY LOADING)
**Scope**: skills/ + context/ + skills/*.md

**Deliverables**:
- [ ] Skill .md files loaded from filesystem
- [ ] Skills cached in Redis
- [ ] ContextBuilder assembles: base_rules + role_rules + matched_skills + state + recent_messages
- [ ] Skill auto-matching based on user input (keyword or LLM router)
- [ ] System prompt changes dynamically per conversation

**Acceptance Test**:
```
1. Create skills/procurement.md with procurement-specific instructions
2. Send "I need to buy 100 laptops"
3. Verify procurement skill was loaded (check Langfuse trace metadata)
4. Agent behaves according to procurement skill instructions
5. Send unrelated query -> procurement skill NOT loaded
```

### v0.4 - Events + Long-Running (PAUSE AND RESUME)
**Scope**: events/ + lock

**Deliverables**:
- [ ] events table in Postgres
- [ ] Redis pub/sub event bus
- [ ] set_waiting tool for agent
- [ ] POST /webhook/{process_id} -> create event -> wake agent
- [ ] Distributed lock: one agent per process at a time
- [ ] Agent resumes with correct context after event
- [ ] Conversation summary compression (Haiku)

**Acceptance Test**:
```
1. Agent processes request, calls set_waiting("approval")
2. Process status = waiting, agent exits
3. POST /webhook with approval event
4. Agent wakes up, reads current state + tasks + new event
5. Agent continues from where it left off
6. Verify lock prevents concurrent execution
```

### v0.5 - Permissions + Guardrails (SAFETY)
**Scope**: permissions/ + guardrails/ + audit/

**Deliverables**:
- [ ] roles.yaml loaded, permissions resolved per user
- [ ] Tools filtered by role (allow/deny)
- [ ] Confirm-required tools pause and ask user
- [ ] Guardrail engine runs before every tool execution
- [ ] Amount limits, rate limits, business rule blocks
- [ ] audit_logs table populated on every tool execution

**Acceptance Test**:
```
1. User with "buyer" role cannot call approve tools
2. User with "manager" role gets confirmation prompt for approve
3. Agent blocked from creating PO > configured amount limit
4. All tool executions appear in audit_logs
5. Guardrail violation logged with reason
```

### v0.6 - Memory (CROSS-PROCESS RECALL)
**Scope**: memory/

**Deliverables**:
- [ ] pgvector extension enabled, memories table
- [ ] Embedding generation (voyage / openai / local)
- [ ] remember, recall, forget tools
- [ ] Scoped retrieval: user -> team -> global merge
- [ ] Auto-recall injected into context by ContextBuilder
- [ ] Redis cache for frequent memories

**Acceptance Test**:
```
1. Agent learns user preference: remember("prefers vendor A for office supplies")
2. New process: user asks to buy office supplies
3. Context includes recalled memory about vendor A preference
4. Agent proactively suggests vendor A
5. Verify semantic search works (fuzzy match, not exact)
```

### v0.7 - Model Router + Audit (COST + COMPLIANCE)
**Scope**: routing/ + audit enhancements

**Deliverables**:
- [ ] ModelRouter selects Haiku/Sonnet/Opus based on task
- [ ] Langfuse tracks model usage and cost per model
- [ ] Audit trail links to Langfuse traces
- [ ] Cost dashboard data available

**Acceptance Test**:
```
1. Simple query ("what's the status?") -> uses Haiku
2. Standard operation ("create a PO") -> uses Sonnet
3. Complex reasoning ("analyze spending patterns") -> uses Opus
4. Langfuse shows different models with cost breakdown
5. Audit logs link to trace IDs
```

### v0.8 - Files + Notifications (DOCUMENTS + ALERTS)
**Scope**: files/ + notifications/

**Deliverables**:
- [ ] File upload endpoint, S3/MinIO storage
- [ ] parse_document tool extracts structured data from PDF
- [ ] generate_report tool creates Excel/PDF output
- [ ] Notification service with pluggable channels
- [ ] notify tool available to agent

**Acceptance Test**:
```
1. Upload invoice PDF
2. Agent parses it, extracts vendor/amount/date
3. Agent creates task based on extracted data
4. Agent sends notification to approver
5. Generated report downloadable via API
```

### v0.9 - Plugin System (EXTENSIBLE)
**Scope**: plugins/

**Deliverables**:
- [ ] PluginLoader reads plugin.yaml from plugin directories
- [ ] Plugin skills registered into SkillRegistry
- [ ] Plugin tools registered into ToolRegistry
- [ ] Plugin guardrails merged into GuardrailEngine
- [ ] Plugin permissions merged into PermissionManager
- [ ] Adding a new business module = adding a plugin folder, zero core changes

**Acceptance Test**:
```
1. Create plugins/procurement/ with skills, tools, config
2. Restart -> procurement capabilities available
3. Remove plugin folder -> capabilities gone
4. Core code unchanged between add/remove
```

### v1.0 - Production Hardening
**Scope**: eval, error handling, testing, docs

**Deliverables**:
- [ ] Auto-eval scoring in Langfuse (task_completion, accuracy, hallucination)
- [ ] Retry logic for transient failures (API, DB, Redis)
- [ ] Graceful degradation (Redis down -> fallback to PG, etc.)
- [ ] Health check endpoint
- [ ] >80% test coverage on core modules
- [ ] API documentation (OpenAPI)
- [ ] Deployment guide (Docker Compose)
- [ ] Load testing results

**Acceptance Test**:
```
1. Full end-to-end flow: create process -> agent works -> tasks created
   -> waiting -> event -> resume -> complete
2. Kill Redis -> agent still works (degraded)
3. Langfuse shows eval scores
4. Docker compose up -> everything runs
5. All tests pass
```

## Key Design Decisions

1. **Agent Harness, not Workflow Engine**: No LangGraph, no predefined graphs. Agent decides.
2. **Stateless Agent, Stateful DB**: Agent is ephemeral, woken by events. State lives in Postgres.
3. **Tasks are Agent-created**: Agent plans its own work. No developer-defined step sequences.
4. **Memory is scoped**: User -> Team -> Global, merged at query time.
5. **Plugins for business modules**: Core is domain-agnostic. Business logic lives in plugins.
6. **Langfuse from day 1**: Observability is not optional.
7. **Redis for real-time, Postgres for truth**: Never store source of truth in Redis.
8. **Model routing for cost**: Not every request needs Opus.
9. **Guardrails before execution**: Safety checks run before every tool call, not after.
10. **Audit everything**: Every tool execution logged for compliance.
