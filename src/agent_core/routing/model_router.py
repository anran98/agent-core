"""Model router - select model based on process config or default."""

from dataclasses import dataclass

from agent_core.config import settings


@dataclass
class ModelChoice:
    model: str
    reason: str


class ModelRouter:
    """Route to configured model. Process-type overrides supported."""

    def __init__(self, overrides: dict[str, str] | None = None):
        self._overrides: dict[str, str] = overrides or {}

    def route(self, user_input: str, tool_count: int = 0, process_type: str = "") -> ModelChoice:
        """Select model based on process type or default."""
        if process_type and process_type in self._overrides:
            return ModelChoice(model=self._overrides[process_type], reason=f"process_type={process_type}")
        return ModelChoice(model=settings.default_model, reason="default")
