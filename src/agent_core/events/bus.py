"""Event bus using Redis pub/sub."""

import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Awaitable

import redis.asyncio as aioredis

from agent_core.db import get_conn

logger = logging.getLogger(__name__)


class Event:
    def __init__(
        self,
        process_id: str,
        type: str,
        source: str,
        payload: dict[str, Any] | None = None,
        id: int | None = None,
    ):
        self.id = id
        self.process_id = process_id
        self.type = type
        self.source = source
        self.payload = payload or {}


class EventBus:
    """Persist events to Postgres, broadcast via Redis pub/sub."""

    def __init__(self, redis_client: aioredis.Redis):
        self.redis = redis_client
        self._handlers: list[Callable[[Event], Awaitable[None]]] = []

    def on_event(self, handler: Callable[[Event], Awaitable[None]]):
        self._handlers.append(handler)

    async def emit(self, event: Event) -> int:
        """Persist event to DB and broadcast via Redis."""
        # 1. Write to Postgres
        async with get_conn() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO events (process_id, type, source, payload, created_at)
                VALUES ($1, $2, $3, $4, $5)
                RETURNING id
                """,
                event.process_id,
                event.type,
                event.source,
                json.dumps(event.payload),
                datetime.now(timezone.utc),
            )
            event.id = row["id"]

        # 2. Broadcast via Redis
        await self.redis.publish(
            f"process:{event.process_id}",
            json.dumps({"event_id": event.id, "type": event.type, "process_id": event.process_id}),
        )
        return event.id

    async def mark_handled(self, event_id: int, error: str | None = None):
        async with get_conn() as conn:
            await conn.execute(
                """
                UPDATE events SET handled = true, handled_at = $1, error = $2
                WHERE id = $3
                """,
                datetime.now(timezone.utc),
                error,
                event_id,
            )

    async def get_unhandled(self, process_id: str | None = None) -> list[Event]:
        async with get_conn() as conn:
            if process_id:
                rows = await conn.fetch(
                    "SELECT * FROM events WHERE handled = false AND process_id = $1 ORDER BY created_at",
                    process_id,
                )
            else:
                rows = await conn.fetch(
                    "SELECT * FROM events WHERE handled = false ORDER BY created_at LIMIT 100"
                )
            return [
                Event(
                    id=r["id"],
                    process_id=r["process_id"],
                    type=r["type"],
                    source=r["source"],
                    payload=json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"],
                )
                for r in rows
            ]

    async def listen(self, pattern: str = "process:*"):
        """Listen for events via Redis pub/sub. Blocking."""
        pubsub = self.redis.pubsub()
        await pubsub.psubscribe(pattern)
        async for msg in pubsub.listen():
            if msg["type"] == "pmessage":
                data = json.loads(msg["data"])
                event = Event(
                    id=data.get("event_id"),
                    process_id=data["process_id"],
                    type=data["type"],
                    source="redis",
                )
                for handler in self._handlers:
                    try:
                        await handler(event)
                    except Exception as e:
                        logger.error(f"Event handler failed: {e}")
