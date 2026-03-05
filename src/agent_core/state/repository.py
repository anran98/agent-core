import json
from datetime import datetime, timezone
from typing import Any

from agent_core.db import get_conn
from agent_core.state.models import Message, Process


class ProcessRepository:

    async def create(self, process: Process) -> Process:
        async with get_conn() as conn:
            now = datetime.now(timezone.utc)
            await conn.execute(
                """
                INSERT INTO processes (id, type, title, status, created_by, data, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                """,
                process.id,
                process.type,
                process.title,
                process.status,
                process.created_by,
                json.dumps(process.data),
                now,
                now,
            )
            process.created_at = now
            process.updated_at = now
            return process

    async def get(self, process_id: str) -> Process | None:
        async with get_conn() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM processes WHERE id = $1", process_id
            )
            if not row:
                return None
            return Process(
                id=row["id"],
                type=row["type"],
                title=row["title"],
                status=row["status"],
                created_by=row["created_by"],
                data=json.loads(row["data"]) if isinstance(row["data"], str) else row["data"],
                conversation_summary=row["conversation_summary"],
                waiting_for=json.loads(row["waiting_for"]) if isinstance(row["waiting_for"], str) and row["waiting_for"] else row["waiting_for"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )

    async def update_status(self, process_id: str, status: str):
        async with get_conn() as conn:
            await conn.execute(
                "UPDATE processes SET status = $1, updated_at = $2 WHERE id = $3",
                status,
                datetime.now(timezone.utc),
                process_id,
            )

    async def update_waiting_for(self, process_id: str, waiting_for: dict | None) -> None:
        async with get_conn() as conn:
            if waiting_for is not None:
                await conn.execute(
                    "UPDATE processes SET waiting_for = $1, status = 'waiting', updated_at = $2 WHERE id = $3",
                    json.dumps(waiting_for),
                    datetime.now(timezone.utc),
                    process_id,
                )
            else:
                await conn.execute(
                    "UPDATE processes SET waiting_for = NULL, updated_at = $1 WHERE id = $2",
                    datetime.now(timezone.utc),
                    process_id,
                )

    async def update_data(self, process_id: str, key: str, value: Any) -> None:
        async with get_conn() as conn:
            patch = json.dumps({key: value})
            await conn.execute(
                "UPDATE processes SET data = data || $1::jsonb, updated_at = $2 WHERE id = $3",
                patch,
                datetime.now(timezone.utc),
                process_id,
            )

    async def update_summary(self, process_id: str, summary: str):
        async with get_conn() as conn:
            await conn.execute(
                "UPDATE processes SET conversation_summary = $1, updated_at = $2 WHERE id = $3",
                summary,
                datetime.now(timezone.utc),
                process_id,
            )


class MessageRepository:

    async def append(self, message: Message) -> Message:
        async with get_conn() as conn:
            content_json = json.dumps(message.content)
            row = await conn.fetchrow(
                """
                INSERT INTO messages (process_id, role, content, actor, tool_name, trace_id, created_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id, created_at
                """,
                message.process_id,
                message.role,
                content_json,
                message.actor,
                message.tool_name,
                message.trace_id,
                datetime.now(timezone.utc),
            )
            message.id = row["id"]
            message.created_at = row["created_at"]
            return message

    async def get_recent(self, process_id: str, limit: int = 20) -> list[Message]:
        async with get_conn() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM messages
                WHERE process_id = $1
                ORDER BY created_at DESC
                LIMIT $2
                """,
                process_id,
                limit,
            )
            messages = []
            for row in reversed(rows):  # chronological order
                content = json.loads(row["content"]) if isinstance(row["content"], str) else row["content"]
                messages.append(
                    Message(
                        id=row["id"],
                        process_id=row["process_id"],
                        role=row["role"],
                        content=content,
                        actor=row["actor"],
                        tool_name=row["tool_name"],
                        trace_id=row["trace_id"],
                        created_at=row["created_at"],
                    )
                )
            return messages
