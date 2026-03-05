from fastapi import APIRouter
from pydantic import BaseModel
from typing import Any

router = APIRouter(prefix="/webhook", tags=["webhooks"])


class WebhookRequest(BaseModel):
    type: str
    source: str
    payload: dict[str, Any] = {}


@router.post("/{process_id}")
async def receive_webhook(process_id: str, req: WebhookRequest):
    # In v0.4+, this would emit to EventBus and wake the agent.
    # For now, return acknowledgement.
    return {
        "status": "received",
        "process_id": process_id,
        "event_type": req.type,
    }
