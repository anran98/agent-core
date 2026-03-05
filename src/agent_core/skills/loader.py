"""Load skill files from filesystem."""

import hashlib
from pathlib import Path


class SkillLoader:
    """Load .md skill files from a directory."""

    def __init__(self, skills_dir: str | Path):
        self.skills_dir = Path(skills_dir)

    def load(self, name: str) -> str | None:
        """Load a skill by name (without .md extension)."""
        path = self.skills_dir / f"{name}.md"
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def load_all(self) -> dict[str, str]:
        """Load all skill files. Returns {name: content}."""
        skills = {}
        if not self.skills_dir.exists():
            return skills
        for path in sorted(self.skills_dir.glob("*.md")):
            skills[path.stem] = path.read_text(encoding="utf-8")
        return skills

    def list_names(self) -> list[str]:
        """List available skill names."""
        if not self.skills_dir.exists():
            return []
        return sorted(p.stem for p in self.skills_dir.glob("*.md"))
