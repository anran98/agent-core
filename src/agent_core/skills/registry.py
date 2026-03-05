"""Skill registry - match user input to relevant skills."""

import re
from dataclasses import dataclass, field


@dataclass
class Skill:
    name: str
    prompt: str
    triggers: list[str] = field(default_factory=list)  # keywords or patterns
    required_tools: list[str] = field(default_factory=list)


class SkillRegistry:
    """Register skills and resolve which ones to load based on context."""

    def __init__(self):
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill):
        self._skills[skill.name] = skill

    def unregister(self, name: str):
        self._skills.pop(name, None)

    def get(self, name: str) -> Skill | None:
        return self._skills.get(name)

    @property
    def skill_names(self) -> list[str]:
        return list(self._skills.keys())

    def resolve(self, user_input: str) -> list[Skill]:
        """Match user input against skill triggers. Returns matching skills."""
        matched = []
        input_lower = user_input.lower()
        for skill in self._skills.values():
            for trigger in skill.triggers:
                if trigger.lower() in input_lower:
                    matched.append(skill)
                    break
        return matched

    def resolve_all_base(self) -> list[Skill]:
        """Return skills with no triggers (always-on base skills)."""
        return [s for s in self._skills.values() if not s.triggers]
