"""Tests for safety wiring: guardrails + permissions integrated into ToolExecutor."""

import pytest

from agent_core.guardrails.engine import GuardrailEngine, MaxAmountRule, BlockListRule
from agent_core.permissions.manager import PermissionManager, Permissions
from agent_core.tools.executor import ToolExecutor
from agent_core.tools.registry import ToolDefinition, ToolRegistry


@pytest.fixture
def registry_with_handler():
    registry = ToolRegistry()

    async def dummy_handler(**kwargs):
        return {"result": "ok", "input": kwargs}

    registry.register(
        ToolDefinition(
            name="transfer",
            description="Transfer money",
            input_schema={"type": "object", "properties": {"amount": {"type": "number"}}, "required": ["amount"]},
        ),
        dummy_handler,
    )
    registry.register(
        ToolDefinition(
            name="read_data",
            description="Read data",
            input_schema={"type": "object", "properties": {}},
        ),
        dummy_handler,
    )
    return registry


@pytest.fixture
def perm_manager_deny():
    mgr = PermissionManager()
    mgr.set_role("viewer", Permissions(allow=["read_*"], deny=["transfer"]))
    return mgr


@pytest.fixture
def perm_manager_confirm():
    mgr = PermissionManager()
    mgr.set_role("operator", Permissions(allow=["read_*"], confirm=["transfer"]))
    return mgr


@pytest.fixture
def perm_manager_allow():
    mgr = PermissionManager()
    mgr.set_role("admin", Permissions(allow=["*"]))
    return mgr


@pytest.mark.asyncio
async def test_executor_permission_deny(registry_with_handler, perm_manager_deny):
    executor = ToolExecutor(registry_with_handler, permission_manager=perm_manager_deny)
    result = await executor.execute("transfer", {"amount": 100}, user_role="viewer")
    assert result["is_error"] is True
    assert "Permission denied" in result["error"]


@pytest.mark.asyncio
async def test_executor_permission_confirm(registry_with_handler, perm_manager_confirm):
    executor = ToolExecutor(registry_with_handler, permission_manager=perm_manager_confirm)
    result = await executor.execute("transfer", {"amount": 100}, user_role="operator")
    assert result["confirm_required"] is True
    assert result["tool_name"] == "transfer"
    assert result["tool_input"] == {"amount": 100}


@pytest.mark.asyncio
async def test_executor_permission_allow(registry_with_handler, perm_manager_allow):
    executor = ToolExecutor(registry_with_handler, permission_manager=perm_manager_allow)
    result = await executor.execute("transfer", {"amount": 100}, user_role="admin")
    assert result["result"] == "ok"


@pytest.mark.asyncio
async def test_executor_guardrail_blocks(registry_with_handler):
    engine = GuardrailEngine()
    engine.add_rule(MaxAmountRule(tool="transfer", field="amount", limit=1000))
    executor = ToolExecutor(registry_with_handler, guardrail_engine=engine)
    result = await executor.execute("transfer", {"amount": 5000})
    assert result["is_error"] is True
    assert "Guardrail blocked" in result["error"]


@pytest.mark.asyncio
async def test_executor_guardrail_passes(registry_with_handler):
    engine = GuardrailEngine()
    engine.add_rule(MaxAmountRule(tool="transfer", field="amount", limit=1000))
    executor = ToolExecutor(registry_with_handler, guardrail_engine=engine)
    result = await executor.execute("transfer", {"amount": 500})
    assert result["result"] == "ok"


@pytest.mark.asyncio
async def test_executor_no_safety_injected(registry_with_handler):
    """Backward compat: no guardrail or permission manager works as before."""
    executor = ToolExecutor(registry_with_handler)
    result = await executor.execute("transfer", {"amount": 999999})
    assert result["result"] == "ok"


@pytest.mark.asyncio
async def test_executor_permission_checked_before_guardrail(registry_with_handler, perm_manager_deny):
    """Permission deny should short-circuit before guardrail check."""
    engine = GuardrailEngine()
    engine.add_rule(MaxAmountRule(tool="transfer", field="amount", limit=1000))
    executor = ToolExecutor(registry_with_handler, guardrail_engine=engine, permission_manager=perm_manager_deny)
    result = await executor.execute("transfer", {"amount": 500}, user_role="viewer")
    # Should be permission denied, NOT guardrail blocked
    assert result["is_error"] is True
    assert "Permission denied" in result["error"]
