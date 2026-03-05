"""Tests for event-driven agent wake-up."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from agent_core.events.bus import Event, EventBus
from agent_core.events.handlers import AgentWakeHandler
from agent_core.state.models import Message, Process
from agent_core.tools.registry import ToolRegistry
from agent_core.tools.builtin.demo_tools import register_demo_tools


@pytest.fixture
def tool_reg():
    reg = ToolRegistry()
    register_demo_tools(reg)
    return reg


@pytest.fixture
def mock_process_repo():
    repo = AsyncMock()
    return repo


@pytest.fixture
def mock_message_repo():
    repo = AsyncMock()
    repo.get_recent.return_value = []
    return repo


@pytest.fixture
def mock_event_bus():
    bus = AsyncMock(spec=EventBus)
    return bus


@pytest.fixture
def mock_context_builder():
    builder = MagicMock()
    builder.build_system_prompt.return_value = "You are a test agent."
    builder.build_tools.return_value = []
    return builder


@pytest.fixture
def handler(tool_reg, mock_process_repo, mock_message_repo, mock_event_bus, mock_context_builder):
    h = AgentWakeHandler(
        tool_registry=tool_reg,
        process_repo=mock_process_repo,
        message_repo=mock_message_repo,
        event_bus=mock_event_bus,
        context_builder=mock_context_builder,
    )
    h._task_repo = AsyncMock()
    h._task_repo.list_by_process.return_value = []
    return h


def _make_process(status="waiting", waiting_for=None):
    return Process(
        id="proc-1",
        type="order",
        title="Test Order",
        status=status,
        created_by="user-1",
        data={},
        waiting_for=waiting_for,
    )


@pytest.mark.asyncio
async def test_handler_ignores_unknown_process(handler, mock_process_repo):
    mock_process_repo.get.return_value = None
    event = Event(process_id="unknown", type="approval", source="test")
    event.id = 1

    await handler.handle(event)

    mock_process_repo.update_status.assert_not_called()


@pytest.mark.asyncio
async def test_handler_ignores_non_waiting_process(handler, mock_process_repo):
    mock_process_repo.get.return_value = _make_process(status="active")
    event = Event(process_id="proc-1", type="approval", source="test")
    event.id = 2

    await handler.handle(event)

    mock_process_repo.update_status.assert_not_called()


@pytest.mark.asyncio
async def test_handler_ignores_mismatched_event_type(handler, mock_process_repo):
    mock_process_repo.get.return_value = _make_process(
        status="waiting", waiting_for={"event": "payment"}
    )
    event = Event(process_id="proc-1", type="approval", source="test")
    event.id = 3

    await handler.handle(event)

    mock_process_repo.update_status.assert_not_called()


@pytest.mark.asyncio
async def test_handler_wakes_agent_on_match(
    handler, mock_process_repo, mock_message_repo, mock_anthropic_response, mock_langfuse
):
    mock_process_repo.get.return_value = _make_process(
        status="waiting", waiting_for={"event": "approval"}
    )
    event = Event(process_id="proc-1", type="approval", source="webhook")
    event.id = 4

    response = mock_anthropic_response(text="Approval received, proceeding.")

    with patch("agent_core.events.handlers.AgentLoop") as MockLoop:
        mock_loop_instance = AsyncMock()
        mock_result = MagicMock()
        mock_result.response_text = "Approval received, proceeding."
        mock_loop_instance.run.return_value = mock_result
        MockLoop.return_value = mock_loop_instance

        await handler.handle(event)

    # Should clear waiting state
    mock_process_repo.update_waiting_for.assert_called_once_with("proc-1", None)
    mock_process_repo.update_status.assert_called_once_with("proc-1", "active")

    # Should save event message + response
    assert mock_message_repo.append.call_count == 2  # event msg + response

    # Should run agent loop
    mock_loop_instance.run.assert_called_once()


@pytest.mark.asyncio
async def test_handler_marks_event_handled_on_error(
    handler, mock_process_repo, mock_message_repo, mock_event_bus
):
    mock_process_repo.get.return_value = _make_process(
        status="waiting", waiting_for={"event": "approval"}
    )
    event = Event(process_id="proc-1", type="approval", source="webhook")
    event.id = 5

    with patch("agent_core.events.handlers.AgentLoop") as MockLoop:
        mock_loop_instance = AsyncMock()
        mock_loop_instance.run.side_effect = RuntimeError("LLM failed")
        MockLoop.return_value = mock_loop_instance

        await handler.handle(event)

    mock_event_bus.mark_handled.assert_called_with(5, error="LLM failed")
