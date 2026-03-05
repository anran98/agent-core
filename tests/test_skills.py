"""Tests for skill loader and registry."""

import tempfile
from pathlib import Path

import pytest

from agent_core.skills.loader import SkillLoader
from agent_core.skills.registry import Skill, SkillRegistry


class TestSkillLoader:
    def test_load_existing_skill(self, tmp_path):
        (tmp_path / "procurement.md").write_text("# Procurement\nBuy things.")
        loader = SkillLoader(tmp_path)
        content = loader.load("procurement")
        assert content == "# Procurement\nBuy things."

    def test_load_nonexistent_skill(self, tmp_path):
        loader = SkillLoader(tmp_path)
        assert loader.load("nonexistent") is None

    def test_load_all(self, tmp_path):
        (tmp_path / "base_rules.md").write_text("Base rules")
        (tmp_path / "procurement.md").write_text("Procurement")
        (tmp_path / "finance.md").write_text("Finance")
        loader = SkillLoader(tmp_path)
        skills = loader.load_all()
        assert len(skills) == 3
        assert "base_rules" in skills
        assert "procurement" in skills
        assert "finance" in skills

    def test_load_all_empty_dir(self, tmp_path):
        loader = SkillLoader(tmp_path)
        assert loader.load_all() == {}

    def test_load_all_nonexistent_dir(self):
        loader = SkillLoader("/nonexistent/path")
        assert loader.load_all() == {}

    def test_list_names(self, tmp_path):
        (tmp_path / "alpha.md").write_text("A")
        (tmp_path / "beta.md").write_text("B")
        (tmp_path / "not_a_skill.txt").write_text("Ignored")
        loader = SkillLoader(tmp_path)
        names = loader.list_names()
        assert names == ["alpha", "beta"]


class TestSkillRegistry:
    def test_register_and_get(self):
        registry = SkillRegistry()
        skill = Skill(name="procurement", prompt="Help with procurement", triggers=["buy", "purchase", "procurement"])
        registry.register(skill)
        assert registry.get("procurement") is not None
        assert registry.get("procurement").prompt == "Help with procurement"

    def test_unregister(self):
        registry = SkillRegistry()
        skill = Skill(name="test", prompt="test", triggers=["test"])
        registry.register(skill)
        assert "test" in registry.skill_names
        registry.unregister("test")
        assert "test" not in registry.skill_names

    def test_resolve_matches_triggers(self):
        registry = SkillRegistry()
        registry.register(Skill(name="procurement", prompt="P", triggers=["buy", "purchase", "procurement"]))
        registry.register(Skill(name="finance", prompt="F", triggers=["invoice", "payment", "budget"]))

        matched = registry.resolve("I want to buy 100 laptops")
        assert len(matched) == 1
        assert matched[0].name == "procurement"

    def test_resolve_case_insensitive(self):
        registry = SkillRegistry()
        registry.register(Skill(name="procurement", prompt="P", triggers=["purchase"]))

        matched = registry.resolve("PURCHASE order needed")
        assert len(matched) == 1

    def test_resolve_multiple_matches(self):
        registry = SkillRegistry()
        registry.register(Skill(name="procurement", prompt="P", triggers=["buy"]))
        registry.register(Skill(name="budget", prompt="B", triggers=["buy", "budget"]))

        matched = registry.resolve("buy with budget check")
        assert len(matched) == 2

    def test_resolve_no_match(self):
        registry = SkillRegistry()
        registry.register(Skill(name="procurement", prompt="P", triggers=["buy"]))

        matched = registry.resolve("what is the weather?")
        assert matched == []

    def test_resolve_all_base(self):
        registry = SkillRegistry()
        registry.register(Skill(name="base", prompt="Base rules", triggers=[]))  # no triggers = always on
        registry.register(Skill(name="procurement", prompt="P", triggers=["buy"]))

        base = registry.resolve_all_base()
        assert len(base) == 1
        assert base[0].name == "base"
