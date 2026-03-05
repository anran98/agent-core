"""Tests for guardrail engine."""

import pytest

from agent_core.guardrails.engine import (
    BlockListRule,
    GuardrailEngine,
    GuardrailResult,
    MaxAmountRule,
    RateLimitRule,
)


class TestMaxAmountRule:
    def test_allows_under_limit(self):
        rule = MaxAmountRule(tool="create_po", field="total", limit=100000)
        result = rule.check("create_po", {"total": 50000}, {})
        assert result.allowed is True

    def test_blocks_over_limit(self):
        rule = MaxAmountRule(tool="create_po", field="total", limit=100000)
        result = rule.check("create_po", {"total": 150000}, {})
        assert result.allowed is False
        assert "exceeds limit" in result.reason

    def test_ignores_other_tools(self):
        rule = MaxAmountRule(tool="create_po", field="total", limit=100000)
        result = rule.check("echo", {"total": 999999}, {})
        assert result.allowed is True

    def test_allows_missing_field(self):
        rule = MaxAmountRule(tool="create_po", field="total", limit=100000)
        result = rule.check("create_po", {"name": "test"}, {})
        assert result.allowed is True

    def test_exact_limit_allowed(self):
        rule = MaxAmountRule(tool="create_po", field="total", limit=100000)
        result = rule.check("create_po", {"total": 100000}, {})
        assert result.allowed is True


class TestRateLimitRule:
    def test_allows_within_limit(self):
        rule = RateLimitRule(max_calls=3)
        assert rule.check("any", {}, {}).allowed is True
        assert rule.check("any", {}, {}).allowed is True
        assert rule.check("any", {}, {}).allowed is True

    def test_blocks_over_limit(self):
        rule = RateLimitRule(max_calls=2)
        rule.check("any", {}, {})
        rule.check("any", {}, {})
        result = rule.check("any", {}, {})
        assert result.allowed is False
        assert "Rate limit" in result.reason

    def test_reset(self):
        rule = RateLimitRule(max_calls=1)
        rule.check("any", {}, {})
        assert rule.check("any", {}, {}).allowed is False

        rule.reset()
        assert rule.check("any", {}, {}).allowed is True


class TestBlockListRule:
    def test_blocks_listed_value(self):
        rule = BlockListRule(tool="create_po", field="vendor_id", blocked_values=["V-BAD", "V-BANNED"])
        result = rule.check("create_po", {"vendor_id": "V-BAD"}, {})
        assert result.allowed is False
        assert "blocked" in result.reason

    def test_allows_unlisted_value(self):
        rule = BlockListRule(tool="create_po", field="vendor_id", blocked_values=["V-BAD"])
        result = rule.check("create_po", {"vendor_id": "V-GOOD"}, {})
        assert result.allowed is True

    def test_ignores_other_tools(self):
        rule = BlockListRule(tool="create_po", field="vendor_id", blocked_values=["V-BAD"])
        result = rule.check("echo", {"vendor_id": "V-BAD"}, {})
        assert result.allowed is True


class TestGuardrailEngine:
    def test_all_rules_pass(self):
        engine = GuardrailEngine()
        engine.add_rule(MaxAmountRule("create_po", "total", 100000))
        engine.add_rule(BlockListRule("create_po", "vendor_id", ["V-BAD"]))

        result = engine.check("create_po", {"total": 50000, "vendor_id": "V-GOOD"})
        assert result.allowed is True

    def test_first_failure_stops(self):
        engine = GuardrailEngine()
        engine.add_rule(MaxAmountRule("create_po", "total", 100000))
        engine.add_rule(BlockListRule("create_po", "vendor_id", ["V-BAD"]))

        result = engine.check("create_po", {"total": 200000, "vendor_id": "V-BAD"})
        assert result.allowed is False
        assert "exceeds limit" in result.reason  # first rule triggers

    def test_no_rules_allows(self):
        engine = GuardrailEngine()
        result = engine.check("anything", {"any": "input"})
        assert result.allowed is True

    def test_reset_stateful_rules(self):
        engine = GuardrailEngine()
        rate = RateLimitRule(max_calls=1)
        engine.add_rule(rate)

        engine.check("x", {})
        assert engine.check("x", {}).allowed is False

        engine.reset()
        assert engine.check("x", {}).allowed is True
