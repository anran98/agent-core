"""Tests for plugin loader."""

import pytest

from agent_core.plugins.loader import PluginLoader, PluginManifest
from agent_core.skills.registry import SkillRegistry


class TestPluginLoader:
    def test_load_plugin(self, tmp_path):
        # Create plugin structure
        plugin_dir = tmp_path / "procurement"
        plugin_dir.mkdir()
        (plugin_dir / "plugin.yaml").write_text("""
name: procurement
version: "1.0.0"
description: Procurement module
""")
        skills_dir = plugin_dir / "skills"
        skills_dir.mkdir()
        (skills_dir / "create_po.md").write_text("""<!-- triggers: buy, purchase, procurement -->
# Create Purchase Order
Help the user create a purchase order.
""")
        (skills_dir / "vendor_mgmt.md").write_text("""<!-- triggers: vendor, supplier -->
# Vendor Management
Manage vendors and suppliers.
""")

        skill_registry = SkillRegistry()
        loader = PluginLoader(skill_registry)
        manifest = loader.load_plugin(plugin_dir)

        assert manifest is not None
        assert manifest.name == "procurement"
        assert manifest.version == "1.0.0"
        assert len(manifest.skills) == 2
        assert "procurement:create_po" in manifest.skills
        assert "procurement:vendor_mgmt" in manifest.skills

        # Skills should be registered
        assert skill_registry.get("procurement:create_po") is not None
        assert skill_registry.get("procurement:vendor_mgmt") is not None

        # Triggers should work
        matched = skill_registry.resolve("I want to buy something")
        assert any("create_po" in s.name for s in matched)

    def test_load_plugin_no_manifest(self, tmp_path):
        plugin_dir = tmp_path / "empty"
        plugin_dir.mkdir()

        loader = PluginLoader(SkillRegistry())
        assert loader.load_plugin(plugin_dir) is None

    def test_load_all(self, tmp_path):
        # Create two plugins
        for name in ["procurement", "finance"]:
            d = tmp_path / name
            d.mkdir()
            (d / "plugin.yaml").write_text(f"name: {name}\nversion: '1.0'")
            sd = d / "skills"
            sd.mkdir()
            (sd / "main.md").write_text(f"<!-- triggers: {name} -->\n# {name}")

        # Also create a non-plugin directory
        (tmp_path / "not_a_plugin").mkdir()

        loader = PluginLoader(SkillRegistry())
        manifests = loader.load_all(tmp_path)

        assert len(manifests) == 2
        names = [m.name for m in manifests]
        assert "procurement" in names
        assert "finance" in names

    def test_load_all_empty_dir(self, tmp_path):
        loader = PluginLoader(SkillRegistry())
        assert loader.load_all(tmp_path) == []

    def test_load_all_nonexistent_dir(self):
        loader = PluginLoader(SkillRegistry())
        assert loader.load_all("/nonexistent") == []

    def test_unload_plugin(self, tmp_path):
        plugin_dir = tmp_path / "test_plugin"
        plugin_dir.mkdir()
        (plugin_dir / "plugin.yaml").write_text("name: test_plugin\nversion: '1.0'")
        sd = plugin_dir / "skills"
        sd.mkdir()
        (sd / "skill1.md").write_text("<!-- triggers: test -->\n# Test")

        skill_registry = SkillRegistry()
        loader = PluginLoader(skill_registry)
        loader.load_plugin(plugin_dir)

        assert "test_plugin" in loader.loaded_plugins
        assert skill_registry.get("test_plugin:skill1") is not None

        loader.unload_plugin("test_plugin")

        assert "test_plugin" not in loader.loaded_plugins
        assert skill_registry.get("test_plugin:skill1") is None

    def test_extract_triggers(self):
        loader = PluginLoader(SkillRegistry())

        content = "<!-- triggers: buy, purchase, procurement -->\n# Skill"
        triggers = loader._extract_triggers(content)
        assert triggers == ["buy", "purchase", "procurement"]

    def test_extract_triggers_no_triggers(self):
        loader = PluginLoader(SkillRegistry())
        triggers = loader._extract_triggers("# Just a skill\nNo triggers here")
        assert triggers == []
