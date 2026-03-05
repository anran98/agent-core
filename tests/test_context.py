"""Tests for context builder."""

import pytest

from agent_core.context.builder import ContextBuilder
from agent_core.skills.registry import Skill, SkillRegistry
from agent_core.state.models import Process
from agent_core.tasks.models import Task
from agent_core.tools.registry import ToolRegistry
from agent_core.tools.builtin.demo_tools import register_demo_tools


@pytest.fixture
def skill_registry():
    registry = SkillRegistry()
    registry.register(Skill(name="base", prompt="You are a helpful business assistant.", triggers=[]))
    registry.register(Skill(name="procurement", prompt="Help with procurement. Check inventory before ordering.", triggers=["buy", "purchase", "procurement"]))
    registry.register(Skill(name="finance", prompt="Help with finance. Verify budget before approval.", triggers=["invoice", "payment", "budget"]))
    return registry


@pytest.fixture
def context_builder(tool_registry, skill_registry):
    return ContextBuilder(tool_registry=tool_registry, skill_registry=skill_registry)


class TestBuildSystemPrompt:
    def test_base_skill_always_included(self, context_builder):
        prompt = context_builder.build_system_prompt()
        assert "helpful business assistant" in prompt

    def test_procurement_skill_loaded_on_trigger(self, context_builder):
        prompt = context_builder.build_system_prompt(user_input="I want to buy laptops")
        assert "procurement" in prompt.lower()
        assert "Check inventory" in prompt

    def test_finance_skill_not_loaded_for_procurement(self, context_builder):
        prompt = context_builder.build_system_prompt(user_input="I want to buy laptops")
        assert "Verify budget" not in prompt

    def test_process_context_included(self, context_builder):
        process = Process(id="PO-001", type="procurement", title="Buy laptops", status="active", created_by="zhang")
        prompt = context_builder.build_system_prompt(process=process)
        assert "PO-001" in prompt
        assert "procurement" in prompt
        assert "Buy laptops" in prompt

    def test_process_summary_included(self, context_builder):
        process = Process(
            id="PO-001", type="procurement", title="Buy laptops",
            status="active", created_by="zhang",
            conversation_summary="User wants to buy 100 Dell laptops at $5000 each.",
        )
        prompt = context_builder.build_system_prompt(process=process)
        assert "100 Dell laptops" in prompt

    def test_tasks_included(self, context_builder):
        tasks = [
            Task(id="t1", process_id="p1", title="Check inventory", status="done", note="12 in stock"),
            Task(id="t2", process_id="p1", title="Get vendor quote", status="in_progress"),
            Task(id="t3", process_id="p1", title="Create PO", status="todo"),
        ]
        prompt = context_builder.build_system_prompt(tasks=tasks)
        assert "[x] Check inventory" in prompt
        assert "12 in stock" in prompt
        assert "[~] Get vendor quote" in prompt
        assert "[ ] Create PO" in prompt

    def test_subtask_indentation(self, context_builder):
        tasks = [
            Task(id="t1", process_id="p1", title="Main task", status="in_progress"),
            Task(id="t2", process_id="p1", title="Subtask", status="todo", parent_id="t1"),
        ]
        prompt = context_builder.build_system_prompt(tasks=tasks)
        # Subtask should be indented
        lines = prompt.split("\n")
        subtask_line = [l for l in lines if "Subtask" in l][0]
        assert subtask_line.startswith("  ")

    def test_memories_included(self, context_builder):
        memories = [
            "User prefers vendor A for office supplies",
            "Company approval threshold is 50000 CNY",
        ]
        prompt = context_builder.build_system_prompt(memories=memories)
        assert "vendor A" in prompt
        assert "50000 CNY" in prompt

    def test_full_context_assembly(self, context_builder):
        process = Process(id="PO-001", type="procurement", title="Buy laptops", status="active", created_by="zhang")
        tasks = [Task(id="t1", process_id="PO-001", title="Check stock", status="done")]
        memories = ["Prefers Dell"]

        prompt = context_builder.build_system_prompt(
            process=process,
            user_input="I want to purchase laptops",
            tasks=tasks,
            memories=memories,
        )

        # All sections present
        assert "helpful business assistant" in prompt  # base skill
        assert "procurement" in prompt.lower()         # matched skill
        assert "PO-001" in prompt                      # process
        assert "Check stock" in prompt                 # tasks
        assert "Prefers Dell" in prompt                # memories


class TestBuildMessages:
    def test_simple_messages(self, context_builder):
        recent = [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi there"},
        ]
        messages = context_builder.build_messages(recent_messages=recent)
        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[1]["role"] == "assistant"

    def test_empty_messages(self, context_builder):
        messages = context_builder.build_messages(recent_messages=[])
        assert messages == []


class TestBuildTools:
    def test_returns_registered_tools(self, context_builder):
        tools = context_builder.build_tools()
        names = [t["name"] for t in tools]
        assert "echo" in names
        assert "get_current_time" in names
