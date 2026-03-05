"""Tests for model router."""

import pytest

from agent_core.routing.model_router import ModelChoice, ModelRouter
from agent_core.config import settings


class TestModelRouter:
    def setup_method(self):
        self.router = ModelRouter()

    def test_default_returns_configured_model(self):
        choice = self.router.route("what is the status of PO-001?")
        assert choice.model == settings.default_model
        assert choice.reason == "default"

    def test_any_input_returns_default(self):
        choice = self.router.route("analyze our spending patterns across Q1 and Q2")
        assert choice.model == settings.default_model

    def test_empty_input_returns_default(self):
        choice = self.router.route("")
        assert choice.model == settings.default_model

    def test_process_type_override(self):
        router = ModelRouter(overrides={"simple": "claude-haiku-4-5-20251001"})
        choice = router.route("anything", process_type="simple")
        assert choice.model == "claude-haiku-4-5-20251001"
        assert "simple" in choice.reason

    def test_unknown_process_type_uses_default(self):
        router = ModelRouter(overrides={"simple": "claude-haiku-4-5-20251001"})
        choice = router.route("anything", process_type="complex")
        assert choice.model == settings.default_model

    def test_tool_count_ignored(self):
        choice = self.router.route("help me with this", tool_count=15)
        assert choice.model == settings.default_model

    def test_model_choice_dataclass(self):
        mc = ModelChoice(model="test-model", reason="test")
        assert mc.model == "test-model"
        assert mc.reason == "test"
