"""Memory store with semantic search via pgvector."""

import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from agent_core.db import get_conn
from agent_core.memory.models import Memory


class MemoryStore:
    """CRUD + semantic search for memories."""

    def __init__(self, embed_fn=None):
        self._embed_fn = embed_fn  # async callable: str -> list[float]

    async def remember(self, memory: Memory) -> Memory:
        if not memory.id:
            memory.id = str(uuid4())
        now = datetime.now(timezone.utc)

        embedding = None
        if self._embed_fn:
            embedding = await self._embed_fn(memory.content)

        async with get_conn() as conn:
            if embedding:
                await conn.execute(
                    """
                    INSERT INTO memories (id, scope, owner_id, content, category, embedding, source, process_id, active, created_at, updated_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                    """,
                    memory.id, memory.scope, memory.owner_id, memory.content,
                    memory.category, json.dumps(embedding), memory.source,
                    memory.process_id, memory.active, now, now,
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO memories (id, scope, owner_id, content, category, source, process_id, active, created_at, updated_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                    """,
                    memory.id, memory.scope, memory.owner_id, memory.content,
                    memory.category, memory.source, memory.process_id,
                    memory.active, now, now,
                )

        memory.created_at = now
        memory.updated_at = now
        return memory

    async def recall(self, query: str, user_id: str, team_id: str | None = None, limit: int = 10) -> list[Memory]:
        """Recall memories by keyword search (semantic search when embeddings available)."""
        async with get_conn() as conn:
            # Fallback to ILIKE keyword search when no embedding
            params = [f"%{query}%", user_id, limit]
            scope_filter = "(scope = 'user' AND owner_id = $2) OR (scope = 'global')"
            if team_id:
                scope_filter += f" OR (scope = 'team' AND owner_id = ${len(params) + 1})"
                params.append(team_id)

            rows = await conn.fetch(
                f"""
                SELECT * FROM memories
                WHERE active = true AND content ILIKE $1
                AND ({scope_filter})
                ORDER BY access_count DESC, created_at DESC
                LIMIT $3
                """,
                *params,
            )

            # Update access counts
            if rows:
                ids = [r["id"] for r in rows]
                await conn.execute(
                    "UPDATE memories SET access_count = access_count + 1, last_accessed = $1 WHERE id = ANY($2)",
                    datetime.now(timezone.utc),
                    ids,
                )

            return [self._row_to_memory(r) for r in rows]

    async def forget(self, memory_id: str) -> bool:
        async with get_conn() as conn:
            result = await conn.execute(
                "UPDATE memories SET active = false, updated_at = $1 WHERE id = $2",
                datetime.now(timezone.utc),
                memory_id,
            )
            return "UPDATE 1" in result

    async def get(self, memory_id: str) -> Memory | None:
        async with get_conn() as conn:
            row = await conn.fetchrow("SELECT * FROM memories WHERE id = $1", memory_id)
            if not row:
                return None
            return self._row_to_memory(row)

    def _row_to_memory(self, row) -> Memory:
        return Memory(
            id=row["id"],
            scope=row["scope"],
            owner_id=row["owner_id"],
            content=row["content"],
            category=row.get("category"),
            source=row["source"],
            process_id=row.get("process_id"),
            active=row["active"],
            last_accessed=row.get("last_accessed"),
            access_count=row.get("access_count", 0),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
