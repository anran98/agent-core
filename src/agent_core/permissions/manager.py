"""Role-based permission management."""

from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Permissions:
    allow: list[str] = field(default_factory=list)
    deny: list[str] = field(default_factory=list)
    confirm: list[str] = field(default_factory=list)

    def check(self, tool_name: str) -> str:
        """Check if a tool is allowed.

        Returns: 'allow', 'deny', or 'confirm'.
        """
        # Deny takes priority
        for pattern in self.deny:
            if fnmatch(tool_name, pattern):
                return "deny"

        # Then confirm
        for pattern in self.confirm:
            if fnmatch(tool_name, pattern):
                return "confirm"

        # Then allow
        for pattern in self.allow:
            if fnmatch(tool_name, pattern):
                return "allow"

        # Default deny if no match
        return "deny"


class PermissionManager:
    """Load role configs and resolve permissions per user."""

    def __init__(self, config_path: str | Path | None = None):
        self._roles: dict[str, Permissions] = {}
        if config_path:
            self.load_config(config_path)

    def load_config(self, path: str | Path):
        path = Path(path)
        if not path.exists():
            return
        with open(path) as f:
            data = yaml.safe_load(f)
        for role_name, role_data in data.get("roles", {}).items():
            self._roles[role_name] = Permissions(
                allow=role_data.get("allow", []),
                deny=role_data.get("deny", []),
                confirm=role_data.get("confirm", []),
            )

    def set_role(self, role_name: str, permissions: Permissions):
        self._roles[role_name] = permissions

    def resolve(self, role: str) -> Permissions:
        """Get permissions for a role. Falls back to empty (deny-all) if unknown."""
        return self._roles.get(role, Permissions())

    def filter_tools(self, role: str, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Filter tool list to only those allowed for a role."""
        perms = self.resolve(role)
        return [t for t in tools if perms.check(t["name"]) != "deny"]
