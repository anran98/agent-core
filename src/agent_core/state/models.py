from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class Process(BaseModel):
    id: str
    type: str
    title: str
    status: str = "active"  # active | waiting | completed | failed
    created_by: str
    data: dict[str, Any] = Field(default_factory=dict)
    conversation_summary: str | None = None
    waiting_for: dict[str, Any] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Message(BaseModel):
    id: int | None = None
    process_id: str
    role: str  # user | assistant | tool_use | tool_result
    content: Any  # str or list of content blocks
    actor: str | None = None
    tool_name: str | None = None
    trace_id: str | None = None
    created_at: datetime | None = None
