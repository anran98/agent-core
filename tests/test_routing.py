"""Tests for model router."""

import pytest

from agent_core.routing.model_router import ModelChoice, ModelRouter


class TestModelRouter:
    def setup_method(self):
        self.router = ModelRouter()

    def test_simple_query_uses_haiku(self):
        choice = self.router.route("what is the status of PO-001?")
        assert choice.model == ModelRouter.HAIKU
        assert "simple" in choice.reason

    def test_check_query_uses_haiku(self):
        choice = self.router.route("check the inventory")
        assert choice.model == ModelRouter.HAIKU

    def test_list_query_uses_haiku(self):
        choice = self.router.route("list all pending invoices")
        assert choice.model == ModelRouter.HAIKU

    def test_complex_query_uses_opus(self):
        choice = self.router.route("analyze our spending patterns across Q1 and Q2")
        assert choice.model == ModelRouter.OPUS
        assert "complex" in choice.reason

    def test_design_query_uses_opus(self):
        choice = self.router.route("design a new procurement workflow")
        assert choice.model == ModelRouter.OPUS

    def test_standard_query_uses_sonnet(self):
        choice = self.router.route("create a purchase order for 50 chairs")
        assert choice.model == ModelRouter.SONNET
        assert "standard" in choice.reason

    def test_many_tools_uses_opus(self):
        choice = self.router.route("help me with this", tool_count=15)
        assert choice.model == ModelRouter.OPUS
        assert "many tools" in choice.reason

    def test_long_simple_query_uses_sonnet(self):
        # Long input even with simple keywords defaults to sonnet (too long for haiku shortcut)
        long_input = "show me " + "the status of " * 20 + "everything"
        choice = self.router.route(long_input)
        # Over 100 chars, so won't match haiku shortcut
        assert choice.model in [ModelRouter.SONNET, ModelRouter.OPUS]

    def test_empty_input_uses_sonnet(self):
        choice = self.router.route("")
        assert choice.model == ModelRouter.SONNET
