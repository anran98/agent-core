"""Demo tools for v0.1 testing."""

from agent_core.tools.registry import ToolDefinition, ToolRegistry


async def echo_handler(message: str) -> str:
    """Echo back the message."""
    return f"Echo: {message}"


async def get_current_time_handler() -> str:
    """Return current UTC time."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def register_demo_tools(registry: ToolRegistry):
    """Register demo tools for testing."""

    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo back a message. Use this to test tool calling.",
            input_schema={
                "type": "object",
                "properties": {
                    "message": {
                        "type": "string",
                        "description": "The message to echo back",
                    }
                },
                "required": ["message"],
            },
        ),
        echo_handler,
    )

    registry.register(
        ToolDefinition(
            name="get_current_time",
            description="Get the current UTC time.",
            input_schema={
                "type": "object",
                "properties": {},
            },
        ),
        get_current_time_handler,
    )
