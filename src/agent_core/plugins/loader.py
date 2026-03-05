"""Plugin loader - load business modules from plugin directories."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from agent_core.skills.registry import Skill, SkillRegistry


@dataclass
class PluginManifest:
    name: str
    version: str = "0.0.0"
    description: str = ""
    skills: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)


class PluginLoader:
    """Load plugins from directories into core registries."""

    def __init__(self, skill_registry: SkillRegistry):
        self.skill_registry = skill_registry
        self._loaded: dict[str, PluginManifest] = {}

    def load_plugin(self, plugin_dir: str | Path) -> PluginManifest | None:
        """Load a single plugin from its directory."""
        plugin_dir = Path(plugin_dir)
        manifest_path = plugin_dir / "plugin.yaml"

        if not manifest_path.exists():
            return None

        with open(manifest_path) as f:
            data = yaml.safe_load(f)

        manifest = PluginManifest(
            name=data.get("name", plugin_dir.name),
            version=data.get("version", "0.0.0"),
            description=data.get("description", ""),
        )

        # Load skills
        skills_dir = plugin_dir / "skills"
        if skills_dir.exists():
            for skill_file in sorted(skills_dir.glob("*.md")):
                content = skill_file.read_text(encoding="utf-8")
                # Extract triggers from frontmatter-style comments
                triggers = self._extract_triggers(content)
                skill = Skill(
                    name=f"{manifest.name}:{skill_file.stem}",
                    prompt=content,
                    triggers=triggers,
                )
                self.skill_registry.register(skill)
                manifest.skills.append(skill.name)

        self._loaded[manifest.name] = manifest
        return manifest

    def load_all(self, plugins_dir: str | Path) -> list[PluginManifest]:
        """Load all plugins from a parent directory."""
        plugins_dir = Path(plugins_dir)
        if not plugins_dir.exists():
            return []

        manifests = []
        for child in sorted(plugins_dir.iterdir()):
            if child.is_dir() and (child / "plugin.yaml").exists():
                manifest = self.load_plugin(child)
                if manifest:
                    manifests.append(manifest)
        return manifests

    def unload_plugin(self, name: str):
        """Unload a plugin's skills from registries."""
        manifest = self._loaded.get(name)
        if not manifest:
            return
        for skill_name in manifest.skills:
            self.skill_registry.unregister(skill_name)
        del self._loaded[name]

    @property
    def loaded_plugins(self) -> list[str]:
        return list(self._loaded.keys())

    def _extract_triggers(self, content: str) -> list[str]:
        """Extract trigger keywords from skill content.

        Looks for a line like: <!-- triggers: buy, purchase, procurement -->
        """
        for line in content.split("\n")[:10]:  # check first 10 lines
            if "triggers:" in line.lower():
                # Extract from HTML comment or plain text
                parts = line.split("triggers:", 1)[-1]
                parts = parts.replace("-->", "").strip()
                return [t.strip() for t in parts.split(",") if t.strip()]
        return []
