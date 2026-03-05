"""Multi-channel notification service."""

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from typing import Any

from agent_core.tools.registry import ToolDefinition, ToolRegistry


@dataclass
class Notification:
    to: str
    message: str
    channel: str = "auto"
    urgency: str = "normal"  # low | normal | high


class NotificationChannel(ABC):
    @abstractmethod
    async def send(self, notification: Notification) -> dict[str, Any]:
        ...


class LogChannel(NotificationChannel):
    """Default channel that logs notifications (for dev/testing)."""

    def __init__(self, max_history: int = 1000):
        self.sent: deque[Notification] = deque(maxlen=max_history)

    async def send(self, notification: Notification) -> dict[str, Any]:
        self.sent.append(notification)
        return {"status": "logged", "to": notification.to, "message": notification.message}


class WebhookChannel(NotificationChannel):
    """Send notification via HTTP webhook."""

    def __init__(self, url: str):
        self.url = url

    async def send(self, notification: Notification) -> dict[str, Any]:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.post(self.url, json={
                "to": notification.to,
                "message": notification.message,
                "urgency": notification.urgency,
            })
            return {"status": "sent", "status_code": resp.status_code}


class NotificationService:
    """Route notifications to the right channel."""

    def __init__(self):
        self._channels: dict[str, NotificationChannel] = {}
        self._default_channel = "log"

    def register_channel(self, name: str, channel: NotificationChannel):
        self._channels[name] = channel

    def set_default(self, name: str):
        self._default_channel = name

    async def send(self, notification: Notification) -> dict[str, Any]:
        channel_name = notification.channel if notification.channel != "auto" else self._default_channel
        channel = self._channels.get(channel_name)
        if not channel:
            return {"error": f"Unknown channel: {channel_name}", "is_error": True}
        return await channel.send(notification)


_notification_service: NotificationService | None = None


def set_notification_service(svc: NotificationService):
    global _notification_service
    _notification_service = svc


async def notify_handler(to: str, message: str, channel: str = "auto", urgency: str = "normal") -> dict:
    if not _notification_service:
        return {"error": "Notification service not initialized", "is_error": True}
    return await _notification_service.send(Notification(to=to, message=message, channel=channel, urgency=urgency))


def register_notification_tools(registry: ToolRegistry):
    registry.register(
        ToolDefinition(
            name="notify",
            description="Send a notification to a user or role.",
            input_schema={
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "User ID or role to notify"},
                    "message": {"type": "string", "description": "Notification message"},
                    "channel": {"type": "string", "enum": ["auto", "email", "dingtalk", "wechat", "webhook", "log"], "default": "auto"},
                    "urgency": {"type": "string", "enum": ["low", "normal", "high"], "default": "normal"},
                },
                "required": ["to", "message"],
            },
        ),
        notify_handler,
    )
