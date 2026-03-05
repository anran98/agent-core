"""Model router - select optimal model based on task complexity."""

from dataclasses import dataclass


@dataclass
class ModelChoice:
    model: str
    reason: str


class ModelRouter:
    """Route to Haiku/Sonnet/Opus based on intent and complexity."""

    HAIKU = "claude-haiku-4-5-20251001"
    SONNET = "claude-sonnet-4-6"
    OPUS = "claude-opus-4-6"

    # Keywords suggesting simple tasks -> Haiku
    SIMPLE_KEYWORDS = [
        "status", "check", "list", "show", "what is", "how many",
        "get", "fetch", "look up", "query",
    ]

    # Keywords suggesting complex tasks -> Opus
    COMPLEX_KEYWORDS = [
        "analyze", "compare", "design", "plan", "strategy",
        "evaluate", "assess", "recommend", "optimize", "debug",
        "investigate", "troubleshoot", "architect",
    ]

    def route(self, user_input: str, tool_count: int = 0, process_type: str = "") -> ModelChoice:
        """Select model based on input analysis."""
        input_lower = user_input.lower()

        # Short queries with simple keywords -> Haiku
        if len(user_input) < 100 and any(kw in input_lower for kw in self.SIMPLE_KEYWORDS):
            return ModelChoice(model=self.HAIKU, reason="simple query")

        # Complex keywords or long input -> Opus
        if any(kw in input_lower for kw in self.COMPLEX_KEYWORDS):
            return ModelChoice(model=self.OPUS, reason="complex reasoning required")

        # Many tools available suggests complex task -> Opus
        if tool_count > 10:
            return ModelChoice(model=self.OPUS, reason="many tools available")

        # Default -> Sonnet (balanced)
        return ModelChoice(model=self.SONNET, reason="standard operation")
