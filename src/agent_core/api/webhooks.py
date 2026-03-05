from fastapi import APIRouter, Request
from pydantic import BaseModel
from typing import Any

router = APIRouter(prefix="/webhook", tags=["webhooks"])


class WebhookRequest(BaseModel):
    type: str
    source: str
    payload: dict[str, Any] = {}


@router.post("/{process_id}", status_code=202)
async def receive_webhook(process_id: str, req: WebhookRequest, request: Request):
    event_bus = getattr(request.app.state, "event_bus", None)
    if not event_bus:
        return {
            "status": "received",
            "process_id": process_id,
            "event_type": req.type,
        }

    from agent_core.events.bus import Event

    event = Event(process_id=process_id, type=req.type, source=req.source, payload=req.payload)
    event_id = await event_bus.emit(event)
    return {"status": "accepted", "event_id": event_id}
