import traceback
from typing import Any

from agent_core.tools.registry import ToolRegistry


class ToolExecutor:
    """Execute tool calls with error handling and tracing."""

    def __init__(self, registry: ToolRegistry, langfuse=None):
        self.registry = registry
        self._langfuse = langfuse

    async def execute(
        self, tool_name: str, tool_input: dict[str, Any], *, trace_id: str | None = None
    ) -> dict[str, Any]:
        """Execute a tool and return the result."""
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

            return output

        except Exception as e:
            error_msg = f"{type(e).__name__}: {e}"
            if span:
                span.end(
                    output={"error": error_msg, "traceback": traceback.format_exc()},
                    level="ERROR",
                )
            return {"error": error_msg, "is_error": True}
