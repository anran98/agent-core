"""Tests for process management tools."""

import pytest
from unittest.mock import AsyncMock

from agent_core.tools.builtin.process_tools import (
    set_waiting_handler,
    update_process_data_handler,
    set_process_repo,
    set_current_process_id,
)


@pytest.fixture(autouse=True)
def reset_module_state():
    set_process_repo(None)
    set_current_process_id(None)
    yield
    set_process_repo(None)
    set_current_process_id(None)


@pytest.fixture
def mock_process_repo():
    repo = AsyncMock()
    repo.update_waiting_for = AsyncMock()
    repo.update_data = AsyncMock()
    return repo


@pytest.mark.asyncio
async def test_set_waiting_no_repo():
    result = await set_waiting_handler(event_type="approval")
    assert result["is_error"] is True
    assert "not initialized" in result["error"]


@pytest.mark.asyncio
async def test_set_waiting_no_process_id(mock_process_repo):
    set_process_repo(mock_process_repo)
    result = await set_waiting_handler(event_type="approval")
    assert result["is_error"] is True
    assert "No current process" in result["error"]


@pytest.mark.asyncio
async def test_set_waiting_success(mock_process_repo):
    set_process_repo(mock_process_repo)
    set_current_process_id("proc-1")

    result = await set_waiting_handler(event_type="approval", timeout_minutes=30)

    assert result["status"] == "waiting"
    assert result["waiting_for"] == "approval"
    mock_process_repo.update_waiting_for.assert_called_once_with(
        "proc-1", {"event": "approval", "timeout_minutes": 30}
    )


@pytest.mark.asyncio
async def test_set_waiting_no_timeout(mock_process_repo):
    set_process_repo(mock_process_repo)
    set_current_process_id("proc-1")

    result = await set_waiting_handler(event_type="payment")

    assert result["status"] == "waiting"
    mock_process_repo.update_waiting_for.assert_called_once_with(
        "proc-1", {"event": "payment"}
    )


@pytest.mark.asyncio
async def test_update_process_data_no_repo():
    result = await update_process_data_handler(key="status", value="done")
    assert result["is_error"] is True


@pytest.mark.asyncio
async def test_update_process_data_no_process_id(mock_process_repo):
    set_process_repo(mock_process_repo)
    result = await update_process_data_handler(key="status", value="done")
    assert result["is_error"] is True


@pytest.mark.asyncio
async def test_update_process_data_success(mock_process_repo):
    set_process_repo(mock_process_repo)
    set_current_process_id("proc-1")

    result = await update_process_data_handler(key="amount", value=500)

    assert result["updated_key"] == "amount"
    mock_process_repo.update_data.assert_called_once_with("proc-1", "amount", 500)
