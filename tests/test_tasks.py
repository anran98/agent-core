"""Tests for task models and task tools (unit tests, no DB)."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timezone

from agent_core.tasks.models import Task
from agent_core.tools.builtin.task_tools import (
    create_task_handler,
    update_task_handler,
    list_tasks_handler,
    register_task_tools,
)
from agent_core.tools.registry import ToolRegistry


class TestTaskModel:
    def test_defaults(self):
        task = Task(process_id="p1", title="Do something")
        assert task.status == "todo"
        assert task.parent_id is None
        assert task.note is None
        assert task.sort_order == 0

    def test_all_fields(self):
        task = Task(
            id="t1",
            process_id="p1",
            parent_id="t0",
            title="Subtask",
            status="in_progress",
            note="Working on it",
            sort_order=2,
        )
        assert task.id == "t1"
        assert task.parent_id == "t0"
        assert task.status == "in_progress"

    def test_valid_statuses(self):
        for status in ["todo", "in_progress", "waiting", "done", "failed"]:
            task = Task(process_id="p1", title="test", status=status)
            assert task.status == status


class TestTaskToolRegistration:
    def test_registers_three_tools(self):
        registry = ToolRegistry()
        register_task_tools(registry)
        names = registry.tool_names
        assert "create_task" in names
        assert "update_task" in names
        assert "list_tasks" in names
        assert len(names) == 3

    def test_tools_have_correct_schema(self):
        registry = ToolRegistry()
        register_task_tools(registry)
        tools = registry.resolve()

        create = next(t for t in tools if t["name"] == "create_task")
        assert "title" in create["input_schema"]["properties"]
        assert "process_id" in create["input_schema"]["properties"]
        assert "title" in create["input_schema"]["required"]

        update = next(t for t in tools if t["name"] == "update_task")
        assert "task_id" in update["input_schema"]["properties"]
        assert "status" in update["input_schema"]["properties"]

        list_t = next(t for t in tools if t["name"] == "list_tasks")
        assert "process_id" in list_t["input_schema"]["properties"]


class TestCreateTaskHandler:
    @pytest.mark.asyncio
    async def test_creates_task(self):
        mock_repo = AsyncMock()
        created_task = Task(id="t-123", process_id="p1", title="Buy laptops", status="todo")
        created_task.created_at = datetime.now(timezone.utc)
        mock_repo.create.return_value = created_task

        with patch("agent_core.tools.builtin.task_tools._task_repo", mock_repo):
            result = await create_task_handler(title="Buy laptops", process_id="p1")

        assert result["task_id"] == "t-123"
        assert result["title"] == "Buy laptops"
        assert result["status"] == "todo"
        mock_repo.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_creates_subtask(self):
        mock_repo = AsyncMock()
        created_task = Task(id="t-456", process_id="p1", parent_id="t-123", title="Check stock", status="todo")
        mock_repo.create.return_value = created_task

        with patch("agent_core.tools.builtin.task_tools._task_repo", mock_repo):
            result = await create_task_handler(title="Check stock", process_id="p1", parent_id="t-123")

        assert result["task_id"] == "t-456"
        # Verify parent_id was passed through
        call_args = mock_repo.create.call_args[0][0]
        assert call_args.parent_id == "t-123"


class TestUpdateTaskHandler:
    @pytest.mark.asyncio
    async def test_updates_status(self):
        mock_repo = AsyncMock()
        updated_task = Task(id="t-123", process_id="p1", title="Buy laptops", status="done", note="Completed")
        mock_repo.update.return_value = updated_task

        with patch("agent_core.tools.builtin.task_tools._task_repo", mock_repo):
            result = await update_task_handler(task_id="t-123", status="done", note="Completed")

        assert result["status"] == "done"
        assert result["note"] == "Completed"

    @pytest.mark.asyncio
    async def test_task_not_found(self):
        mock_repo = AsyncMock()
        mock_repo.update.return_value = None

        with patch("agent_core.tools.builtin.task_tools._task_repo", mock_repo):
            result = await update_task_handler(task_id="nonexistent", status="done")

        assert result["is_error"] is True
        assert "not found" in result["error"]


class TestListTasksHandler:
    @pytest.mark.asyncio
    async def test_lists_tasks(self):
        mock_repo = AsyncMock()
        mock_repo.list_by_process.return_value = [
            Task(id="t-1", process_id="p1", title="Task 1", status="done", note="OK"),
            Task(id="t-2", process_id="p1", title="Task 2", status="in_progress"),
            Task(id="t-3", process_id="p1", title="Task 3", status="todo", parent_id="t-2"),
        ]

        with patch("agent_core.tools.builtin.task_tools._task_repo", mock_repo):
            result = await list_tasks_handler(process_id="p1")

        assert len(result["tasks"]) == 3
        assert result["tasks"][0]["status"] == "done"
        assert result["tasks"][2]["parent_id"] == "t-2"

    @pytest.mark.asyncio
    async def test_empty_list(self):
        mock_repo = AsyncMock()
        mock_repo.list_by_process.return_value = []

        with patch("agent_core.tools.builtin.task_tools._task_repo", mock_repo):
            result = await list_tasks_handler(process_id="p1")

        assert result["tasks"] == []
