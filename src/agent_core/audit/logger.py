"""Audit trail - log every tool execution."""

import json
from datetime import datetime, timezone
from typing import Any

from agent_core.db import get_conn


class AuditLogger:
    """Write audit logs for every tool execution."""

    async def log(
        self,
        *,
        user_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        tool_input: dict[str, Any] | None = None,
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
        agent_trace_id: str | None = None,
    ) -> int:
        async with get_conn() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO audit_logs (user_id, agent_trace_id, action, resource_type, resource_id, tool_input, before_state, after_state, created_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                RETURNING id
                """,
                user_id,
                agent_trace_id,
                action,
                resource_type,
                resource_id,
                json.dumps(tool_input) if tool_input else None,
                json.dumps(before_state) if before_state else None,
                json.dumps(after_state) if after_state else None,
                datetime.now(timezone.utc),
            )
            return row["id"]

    async def get_logs(
        self,
        *,
        resource_type: str | None = None,
        resource_id: str | None = None,
        user_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        async with get_conn() as conn:
            conditions = []
            params = []
            idx = 1
            if resource_type:
                conditions.append(f"resource_type = ${idx}")
                params.append(resource_type)
                idx += 1
            if resource_id:
                conditions.append(f"resource_id = ${idx}")
                params.append(resource_id)
                idx += 1
            if user_id:
                conditions.append(f"user_id = ${idx}")
                params.append(user_id)
                idx += 1

            where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            params.append(limit)

            rows = await conn.fetch(
                f"SELECT * FROM audit_logs {where} ORDER BY created_at DESC LIMIT ${idx}",
                *params,
            )
            return [dict(r) for r in rows]
