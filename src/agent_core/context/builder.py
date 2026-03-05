"""Context builder - assembles system prompt, messages, and tools for each agent run."""

from typing import Any

from agent_core.skills.registry import SkillRegistry
from agent_core.state.models import Process
from agent_core.tasks.models import Task
from agent_core.tools.registry import ToolRegistry


class ContextBuilder:
    """Build the full agent context for a single run.

    Assembles: base rules + role rules + matched skills + process state + task state + messages.
    """

    def __init__(
        self,
        tool_registry: ToolRegistry,
        skill_registry: SkillRegistry,
    ):
        self.tool_registry = tool_registry
        self.skill_registry = skill_registry

    def build_system_prompt(
        self,
        *,
        process: Process | None = None,
        user_input: str = "",
        user_role: str = "admin",
        tasks: list[Task] | None = None,
        memories: list[str] | None = None,
    ) -> str:
        """Assemble the full system prompt."""
        parts: list[str] = []

        # 1. Base skills (always-on, no triggers)
        for skill in self.skill_registry.resolve_all_base():
            parts.append(skill.prompt)

        # 2. Matched skills based on user input
        if user_input:
            for skill in self.skill_registry.resolve(user_input):
                parts.append(f"\n## Skill: {skill.name}\n{skill.prompt}")

        # 3. Process context
        if process:
            parts.append(f"\n## Current Process\n- ID: {process.id}\n- Type: {process.type}\n- Title: {process.title}\n- Status: {process.status}")
            if process.data:
                parts.append(f"- Data: {process.data}")
            if process.conversation_summary:
                parts.append(f"\n## Conversation History Summary\n{process.conversation_summary}")

        # 4. Task state
        if tasks:
            task_lines = ["\n## Current Tasks"]
            for task in tasks:
                prefix = "  " if task.parent_id else ""
                status_icon = {"todo": "[ ]", "in_progress": "[~]", "waiting": "[?]", "done": "[x]", "failed": "[!]"}.get(task.status, "[ ]")
                line = f"{prefix}{status_icon} {task.title}"
                if task.note:
                    line += f" -- {task.note}"
                task_lines.append(line)
            parts.append("\n".join(task_lines))

        # 5. Memories
        if memories:
            parts.append("\n## Relevant Memories")
            for mem in memories:
                parts.append(f"- {mem}")

        return "\n\n".join(parts)

    def build_messages(
        self,
        *,
        recent_messages: list[dict[str, Any]],
        process: Process | None = None,
    ) -> list[dict[str, Any]]:
        """Build the messages list for Claude API.

        If process has a conversation_summary, it's already in the system prompt.
        Just return recent messages in Claude API format.
        """
        messages = []
        for msg in recent_messages:
            messages.append({"role": msg["role"], "content": msg["content"]})
        return messages

    def build_tools(
        self,
        user_input: str = "",
        permission_manager=None,
        user_role: str = "",
    ) -> list[dict[str, Any]]:
        """Get available tools, scoped by active skills' required_tools and permissions."""
        all_tools = self.tool_registry.resolve()

        # Collect required_tools from active skills
        required: set[str] = set()
        has_scoping = False

        for skill in self.skill_registry.resolve_all_base():
            if skill.required_tools:
                has_scoping = True
                required.update(skill.required_tools)

        if user_input:
            for skill in self.skill_registry.resolve(user_input):
                if skill.required_tools:
                    has_scoping = True
                    required.update(skill.required_tools)

        # If no skill specifies required_tools, return all tools
        if has_scoping:
            tools = [t for t in all_tools if t["name"] in required]
        else:
            tools = all_tools

        # Filter by role permissions
        if permission_manager and user_role:
            tools = permission_manager.filter_tools(user_role, tools)

        return tools
