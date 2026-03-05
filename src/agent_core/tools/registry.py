from typing import Any, Callable, Awaitable

from pydantic import BaseModel


class ToolDefinition(BaseModel):
    """A tool that can be used by the agent."""

    name: str
    description: str
    input_schema: dict[str, Any]


class ToolRegistry:
    """Dynamic tool registration and resolution."""

    def __init__(self):
        self._tools: dict[str, ToolDefinition] = {}
        self._handlers: dict[str, Callable[..., Awaitable[Any]]] = {}

    def register(self, tool: ToolDefinition, handler: Callable[..., Awaitable[Any]]):
        self._tools[tool.name] = tool
        self._handlers[tool.name] = handler

    def unregister(self, name: str):
        self._tools.pop(name, None)
        self._handlers.pop(name, None)

    def get_handler(self, name: str) -> Callable[..., Awaitable[Any]] | None:
        return self._handlers.get(name)

    def resolve(self) -> list[dict[str, Any]]:
        """Return tools in Anthropic API format."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_schema,
            }
            for tool in self._tools.values()
        ]

    @property
    def tool_names(self) -> list[str]:
        return list(self._tools.keys())
