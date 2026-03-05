"""Tests for permission manager."""

import pytest

from agent_core.permissions.manager import PermissionManager, Permissions


class TestPermissions:
    def test_allow_exact_match(self):
        perms = Permissions(allow=["echo", "read_data"], deny=[], confirm=[])
        assert perms.check("echo") == "allow"
        assert perms.check("read_data") == "allow"

    def test_deny_exact_match(self):
        perms = Permissions(allow=["*"], deny=["delete_user"], confirm=[])
        assert perms.check("delete_user") == "deny"

    def test_confirm(self):
        perms = Permissions(allow=["*"], deny=[], confirm=["approve_po"])
        assert perms.check("approve_po") == "confirm"

    def test_wildcard_allow(self):
        perms = Permissions(allow=["query_*"], deny=[], confirm=[])
        assert perms.check("query_invoices") == "allow"
        assert perms.check("query_orders") == "allow"
        assert perms.check("delete_orders") == "deny"  # no match = deny

    def test_deny_takes_priority_over_allow(self):
        perms = Permissions(allow=["*"], deny=["delete_*"], confirm=[])
        assert perms.check("read_data") == "allow"
        assert perms.check("delete_user") == "deny"

    def test_deny_takes_priority_over_confirm(self):
        perms = Permissions(allow=["*"], deny=["approve_*"], confirm=["approve_*"])
        assert perms.check("approve_po") == "deny"

    def test_confirm_takes_priority_over_allow(self):
        perms = Permissions(allow=["*"], deny=[], confirm=["create_po"])
        assert perms.check("create_po") == "confirm"
        assert perms.check("read_data") == "allow"

    def test_default_deny(self):
        perms = Permissions(allow=[], deny=[], confirm=[])
        assert perms.check("anything") == "deny"

    def test_star_allows_all(self):
        perms = Permissions(allow=["*"], deny=[], confirm=[])
        assert perms.check("any_tool_name") == "allow"


class TestPermissionManager:
    def test_set_and_resolve_role(self):
        mgr = PermissionManager()
        mgr.set_role("buyer", Permissions(allow=["query_*", "create_pr"], deny=["approve_*"], confirm=["create_po"]))
        perms = mgr.resolve("buyer")
        assert perms.check("query_invoices") == "allow"
        assert perms.check("approve_po") == "deny"
        assert perms.check("create_po") == "confirm"

    def test_unknown_role_denies_all(self):
        mgr = PermissionManager()
        perms = mgr.resolve("unknown_role")
        assert perms.check("anything") == "deny"

    def test_load_config_from_yaml(self, tmp_path):
        config = tmp_path / "roles.yaml"
        config.write_text("""
roles:
  buyer:
    allow: ["query_*", "create_task"]
    deny: ["approve_*"]
    confirm: ["create_po"]
  admin:
    allow: ["*"]
    deny: []
    confirm: []
""")
        mgr = PermissionManager(config_path=config)
        buyer = mgr.resolve("buyer")
        assert buyer.check("query_stock") == "allow"
        assert buyer.check("approve_po") == "deny"
        assert buyer.check("create_po") == "confirm"

        admin = mgr.resolve("admin")
        assert admin.check("anything") == "allow"

    def test_load_missing_config(self):
        mgr = PermissionManager(config_path="/nonexistent/roles.yaml")
        # Should not crash, just have no roles
        perms = mgr.resolve("any")
        assert perms.check("x") == "deny"

    def test_filter_tools(self):
        mgr = PermissionManager()
        mgr.set_role("buyer", Permissions(allow=["query_*", "echo"], deny=["delete_*"], confirm=[]))
        tools = [
            {"name": "query_stock", "description": "...", "input_schema": {}},
            {"name": "echo", "description": "...", "input_schema": {}},
            {"name": "delete_user", "description": "...", "input_schema": {}},
            {"name": "approve_po", "description": "...", "input_schema": {}},
        ]
        filtered = mgr.filter_tools("buyer", tools)
        names = [t["name"] for t in filtered]
        assert "query_stock" in names
        assert "echo" in names
        assert "delete_user" not in names
        assert "approve_po" not in names  # not in allow list
