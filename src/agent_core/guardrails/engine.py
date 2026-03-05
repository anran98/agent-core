"""Guardrail engine - pre-execution safety checks."""

from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class GuardrailResult:
    allowed: bool
    reason: str = ""


class Rule:
    """Base class for guardrail rules."""

    def check(self, tool_name: str, tool_input: dict[str, Any], context: dict[str, Any]) -> GuardrailResult:
        return GuardrailResult(allowed=True)


class MaxAmountRule(Rule):
    """Block tool calls that exceed an amount limit."""

    def __init__(self, tool: str, field: str, limit: float):
        self.tool = tool
        self.field = field
        self.limit = limit

    def check(self, tool_name: str, tool_input: dict[str, Any], context: dict[str, Any]) -> GuardrailResult:
        if tool_name != self.tool:
            return GuardrailResult(allowed=True)
        amount = tool_input.get(self.field, 0)
        if isinstance(amount, (int, float)) and amount > self.limit:
            return GuardrailResult(
                allowed=False,
                reason=f"{tool_name}: {self.field}={amount} exceeds limit {self.limit}",
            )
        return GuardrailResult(allowed=True)


class RateLimitRule(Rule):
    """Limit number of tool calls per agent run."""

    def __init__(self, max_calls: int):
        self.max_calls = max_calls
        self._call_count = 0

    def check(self, tool_name: str, tool_input: dict[str, Any], context: dict[str, Any]) -> GuardrailResult:
        self._call_count += 1
        if self._call_count > self.max_calls:
            return GuardrailResult(
                allowed=False,
                reason=f"Rate limit exceeded: {self._call_count} > {self.max_calls} calls",
            )
        return GuardrailResult(allowed=True)

    def reset(self):
        self._call_count = 0


class BlockListRule(Rule):
    """Block specific tool+input combinations."""

    def __init__(self, tool: str, field: str, blocked_values: list[str]):
        self.tool = tool
        self.field = field
        self.blocked_values = blocked_values

    def check(self, tool_name: str, tool_input: dict[str, Any], context: dict[str, Any]) -> GuardrailResult:
        if tool_name != self.tool:
            return GuardrailResult(allowed=True)
        value = tool_input.get(self.field)
        if value in self.blocked_values:
            return GuardrailResult(
                allowed=False,
                reason=f"{tool_name}: {self.field}='{value}' is blocked",
            )
        return GuardrailResult(allowed=True)


class GuardrailEngine:
    """Run all guardrail rules before tool execution."""

    def __init__(self):
        self._rules: list[Rule] = []

    def add_rule(self, rule: Rule):
        self._rules.append(rule)

    def check(self, tool_name: str, tool_input: dict[str, Any], context: dict[str, Any] | None = None) -> GuardrailResult:
        """Run all rules. First failure stops."""
        ctx = context or {}
        for rule in self._rules:
            result = rule.check(tool_name, tool_input, ctx)
            if not result.allowed:
                return result
        return GuardrailResult(allowed=True)

    def reset(self):
        """Reset stateful rules (like rate limiter)."""
        for rule in self._rules:
            if hasattr(rule, "reset"):
                rule.reset()
