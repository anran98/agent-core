"""Tests for notification service."""

import pytest

from agent_core.notifications.service import (
    LogChannel,
    Notification,
    NotificationService,
    notify_handler,
    register_notification_tools,
    set_notification_service,
)
from agent_core.tools.registry import ToolRegistry


class TestNotification:
    def test_defaults(self):
        n = Notification(to="user1", message="Hello")
        assert n.channel == "auto"
        assert n.urgency == "normal"


class TestLogChannel:
    @pytest.mark.asyncio
    async def test_logs_notification(self):
        channel = LogChannel()
        n = Notification(to="user1", message="Test msg")
        result = await channel.send(n)
        assert result["status"] == "logged"
        assert len(channel.sent) == 1
        assert channel.sent[0].message == "Test msg"


class TestNotificationService:
    @pytest.mark.asyncio
    async def test_send_via_default_channel(self):
        svc = NotificationService()
        log = LogChannel()
        svc.register_channel("log", log)

        result = await svc.send(Notification(to="user1", message="Hello"))
        assert result["status"] == "logged"
        assert len(log.sent) == 1

    @pytest.mark.asyncio
    async def test_send_via_specific_channel(self):
        svc = NotificationService()
        log1 = LogChannel()
        log2 = LogChannel()
        svc.register_channel("log", log1)
        svc.register_channel("email", log2)

        await svc.send(Notification(to="user1", message="Hello", channel="email"))
        assert len(log1.sent) == 0
        assert len(log2.sent) == 1

    @pytest.mark.asyncio
    async def test_unknown_channel(self):
        svc = NotificationService()
        result = await svc.send(Notification(to="user1", message="Hello", channel="sms"))
        assert result["is_error"] is True


class TestNotifyHandler:
    @pytest.mark.asyncio
    async def test_handler(self):
        svc = NotificationService()
        log = LogChannel()
        svc.register_channel("log", log)
        set_notification_service(svc)

        result = await notify_handler(to="manager1", message="Approval needed")
        assert result["status"] == "logged"

    @pytest.mark.asyncio
    async def test_handler_no_service(self):
        set_notification_service(None)
        result = await notify_handler(to="x", message="y")
        assert result["is_error"] is True


class TestNotificationToolRegistration:
    def test_registers_notify_tool(self):
        registry = ToolRegistry()
        register_notification_tools(registry)
        assert "notify" in registry.tool_names
