from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class Task(BaseModel):
    id: str = ""
    process_id: str
    parent_id: str | None = None
    title: str
    status: str = "todo"  # todo | in_progress | waiting | done | failed
    note: str | None = None
    sort_order: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
