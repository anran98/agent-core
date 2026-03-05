import json
from datetime import datetime, timezone
from uuid import uuid4

from agent_core.db import get_conn
from agent_core.tasks.models import Task


class TaskRepository:

    async def create(self, task: Task) -> Task:
        if not task.id:
            task.id = str(uuid4())
        now = datetime.now(timezone.utc)
        async with get_conn() as conn:
            await conn.execute(
                """
                INSERT INTO tasks (id, process_id, parent_id, title, status, note, sort_order, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                """,
                task.id, task.process_id, task.parent_id, task.title,
                task.status, task.note, task.sort_order, now, now,
            )
        task.created_at = now
        task.updated_at = now
        return task

    async def update(self, task_id: str, status: str | None = None, note: str | None = None) -> Task | None:
        async with get_conn() as conn:
            row = await conn.fetchrow("SELECT * FROM tasks WHERE id = $1", task_id)
            if not row:
                return None
            updates = []
            params = []
            idx = 1
            if status is not None:
                updates.append(f"status = ${idx}")
                params.append(status)
                idx += 1
            if note is not None:
                updates.append(f"note = ${idx}")
                params.append(note)
                idx += 1
            updates.append(f"updated_at = ${idx}")
            params.append(datetime.now(timezone.utc))
            idx += 1
            params.append(task_id)
            await conn.execute(
                f"UPDATE tasks SET {', '.join(updates)} WHERE id = ${idx}",
                *params,
            )
            return await self.get(task_id)

    async def get(self, task_id: str) -> Task | None:
        async with get_conn() as conn:
            row = await conn.fetchrow("SELECT * FROM tasks WHERE id = $1", task_id)
            if not row:
                return None
            return self._row_to_task(row)

    async def list_by_process(self, process_id: str) -> list[Task]:
        async with get_conn() as conn:
            rows = await conn.fetch(
                "SELECT * FROM tasks WHERE process_id = $1 ORDER BY sort_order, created_at",
                process_id,
            )
            return [self._row_to_task(r) for r in rows]

    def _row_to_task(self, row) -> Task:
        return Task(
            id=row["id"],
            process_id=row["process_id"],
            parent_id=row["parent_id"],
            title=row["title"],
            status=row["status"],
            note=row["note"],
            sort_order=row["sort_order"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
