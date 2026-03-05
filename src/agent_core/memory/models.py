from datetime import datetime

from pydantic import BaseModel


class Memory(BaseModel):
    id: str = ""
    scope: str = "user"  # user | team | global
    owner_id: str = ""
    content: str
    category: str | None = None  # preference | fact | rule | learning
    source: str = "agent"  # agent | user | system
    process_id: str | None = None
    active: bool = True
    expires_at: datetime | None = None
    last_accessed: datetime | None = None
    access_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    similarity: float = 0.0  # populated during recall
