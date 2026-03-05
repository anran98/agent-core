import traceback
from typing import Any

from agent_core.tools.registry import ToolRegistry


class ToolExecutor:
    """Execute tool calls with error handling and tracing."""

    def __init__(self, registry: ToolRegistry, langfuse=None, guardrail_engine=None, permission_manager=None, audit_logger=None):
        self.registry = registry
        self._langfuse = langfuse
        self._guardrail_engine = guardrail_engine
        self._permission_manager = permission_manager
        self._audit_logger = audit_logger

    async def execute(
        self, tool_name: str, tool_input: dict[str, Any], *, trace_id: str | None = None, user_role: str = ""
    ) -> dict[str, Any]:
        """Execute a tool and return the result."""
        # 1. Permission check
        if self._permission_manager and user_role:
            perms = self._permission_manager.resolve(user_role)
            decision = perms.check(tool_name)
            if decision == "deny":
                return {"error": f"Permission denied: {tool_name} not allowed for role '{user_role}'", "is_error": True}
            if decision == "confirm":
                return {"confirm_required": True, "tool_name": tool_name, "tool_input": tool_input}

        # 2. Guardrail check
        if self._guardrail_engine:
            gr_result = self._guardrail_engine.check(tool_name, tool_input)
            if not gr_result.allowed:
                return {"error": f"Guardrail blocked: {gr_result.reason}", "is_error": True}

        span = None

        if trace_id and self._langfuse:
            span = self._langfuse.span(
                trace_id=trace_id,
                name=f"tool_exec:{tool_name}",
                input=tool_input,
            )

        handler = self.registry.get_handler(tool_name)
        if not handler:
            error = f"Unknown tool: {tool_name}"
            if span:
                span.end(output={"error": error}, level="ERROR")
            return {"error": error, "is_error": True}

        try:
            result = await handler(**tool_input)
            output = result if isinstance(result, dict) else {"result": result}

            if span:
                span.end(output=output)

            # Audit log successful execution
            if self._audit_logger and user_role:
                try:
                    await self._audit_logger.log(
                        user_id=user_role,
                        action=tool_name,
                        resource_type="tool",
                        resource_id=tool_name,
                        tool_input=tool_input,
                        after_state=output,
                        agent_trace_id=trace_id,
                    )
                except Exception:
                    pass  # Don't fail tool execution on audit error

            return output

        except Exception as e:
            error_msg = f"{type(e).__name__}: {e}"
            if span:
                span.end(
                    output={"error": error_msg, "traceback": traceback.format_exc()},
                    level="ERROR",
                )
            return {"error": error_msg, "is_error": True}
