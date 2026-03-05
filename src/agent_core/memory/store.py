"""Memory store with semantic search via pgvector."""

import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from agent_core.db import get_conn
from agent_core.memory.models import Memory


class MemoryStore:
    """CRUD + semantic search for memories."""

    def __init__(self, embed_fn=None, cache=None):
        self._embed_fn = embed_fn  # async callable: str -> list[float]
        self._cache = cache  # optional MemoryCache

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
        """Recall memories by semantic or keyword search."""
        # Check cache first
        if self._cache:
            cache_key = self._cache.cache_key(user_id, query)
            cached = await self._cache.get(cache_key)
            if cached is not None:
                return cached

        if self._embed_fn:
            results = await self._recall_vector(query, user_id, team_id, limit)
        else:
            results = await self._recall_keyword(query, user_id, team_id, limit)

        # Populate cache
        if self._cache and results:
            cache_key = self._cache.cache_key(user_id, query)
            await self._cache.set(cache_key, results)

        return results

    async def _recall_vector(self, query: str, user_id: str, team_id: str | None, limit: int) -> list[Memory]:
        """Semantic search using embeddings and cosine similarity."""
        query_embedding = await self._embed_fn(query)
        embedding_json = json.dumps(query_embedding)

        async with get_conn() as conn:
            scope_parts = ["(scope = 'user' AND owner_id = $1)", "(scope = 'global')"]
            params: list[Any] = [user_id]
            if team_id:
                params.append(team_id)
                scope_parts.append(f"(scope = 'team' AND owner_id = ${len(params)})")

            scope_filter = " OR ".join(scope_parts)

            # Compute cosine similarity from JSON-stored embeddings
            # Since embedding is stored as TEXT (JSON array), we parse and compute in Python
            rows = await conn.fetch(
                f"""
                SELECT * FROM memories
                WHERE active = true AND embedding IS NOT NULL
                AND ({scope_filter})
                ORDER BY created_at DESC
                LIMIT 100
                """,
                *params,
            )

            # Compute similarity in Python (no pgvector extension required)
            scored = []
            for row in rows:
                stored_emb = json.loads(row["embedding"])
                sim = self._cosine_similarity(query_embedding, stored_emb)
                scored.append((sim, row))

            scored.sort(key=lambda x: x[0], reverse=True)
            top = scored[:limit]

            if top:
                ids = [r["id"] for _, r in top]
                await conn.execute(
                    "UPDATE memories SET access_count = access_count + 1, last_accessed = $1 WHERE id = ANY($2)",
                    datetime.now(timezone.utc),
                    ids,
                )

            results = []
            for sim, row in top:
                mem = self._row_to_memory(row)
                mem.similarity = sim
                results.append(mem)

            return results

    async def _recall_keyword(self, query: str, user_id: str, team_id: str | None, limit: int) -> list[Memory]:
        """Fallback ILIKE keyword search."""
        async with get_conn() as conn:
            params: list[Any] = [f"%{query}%", user_id, limit]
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

            if rows:
                ids = [r["id"] for r in rows]
                await conn.execute(
                    "UPDATE memories SET access_count = access_count + 1, last_accessed = $1 WHERE id = ANY($2)",
                    datetime.now(timezone.utc),
                    ids,
                )

            return [self._row_to_memory(r) for r in rows]

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(x * x for x in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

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
