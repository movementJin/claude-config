#!/usr/bin/env python3
# =============================================================================
# tests/test_mcp_denied.py - Tests for merging mcp-denied.txt into settings.json
# =============================================================================
"""
Unit tests for ccsync.install_mcp_denied().

The function reads the repo file mcp-denied.txt (one MCP server name per line)
and merges every name into the "deniedMcpServers" list of
TARGET/settings.json as {"serverName": "<name>"} objects, the same way
install_permissions() merges permissions-deny.txt into permissions.deny.

Every test runs against a throw-away temp directory: the module-level paths
of ccsync (TARGET, LOG_FILE, MCP_DENIED) are pointed at it, so the real
~/.claude of the machine running the tests is never read or written.

Run from the repo root with:  python -m unittest discover -s tests
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Load ccsync.py by path: it is a script at the repo root, not a package, so a
# plain "import ccsync" would depend on the current working directory.
REPO_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("ccsync", REPO_ROOT / "ccsync.py")
ccsync = importlib.util.module_from_spec(_spec)
sys.modules["ccsync"] = ccsync
_spec.loader.exec_module(ccsync)


class InstallMcpDeniedTest(unittest.TestCase):
    """Behaviour of install_mcp_denied() on a sandboxed TARGET directory."""

    def setUp(self) -> None:
        # Fresh sandbox per test; the attributes patched below are restored
        # in tearDown so tests cannot leak state into each other.
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "claude"
        self.target.mkdir()
        self.repo_file = root / "mcp-denied.txt"
        self.settings = self.target / "settings.json"
        self._saved = {k: getattr(ccsync, k) for k in ("TARGET", "LOG_FILE", "MCP_DENIED")}
        ccsync.TARGET = self.target
        ccsync.LOG_FILE = self.target / "sync.log"
        ccsync.MCP_DENIED = self.repo_file
        # The opt-out variable must not leak in from the developer's shell.
        self._saved_env = os.environ.pop("CLAUDE_CONFIG_NO_MCP_DENY", None)

    def tearDown(self) -> None:
        for key, value in self._saved.items():
            setattr(ccsync, key, value)
        if self._saved_env is not None:
            os.environ["CLAUDE_CONFIG_NO_MCP_DENY"] = self._saved_env
        else:
            os.environ.pop("CLAUDE_CONFIG_NO_MCP_DENY", None)
        self._tmp.cleanup()

    # -- helpers ---------------------------------------------------------------

    def write_repo_list(self, text: str) -> None:
        """Write the repo-side mcp-denied.txt with the given raw text."""
        self.repo_file.write_text(text, encoding="utf-8")

    def write_settings(self, data) -> None:
        """Write TARGET/settings.json from a Python object."""
        self.settings.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def denied_names(self) -> list[str]:
        """Return the serverName values of deniedMcpServers, in file order."""
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        return [e.get("serverName") for e in data.get("deniedMcpServers", [])]

    # -- tests -----------------------------------------------------------------

    def test_adds_listed_names_as_server_name_entries(self) -> None:
        # Names may contain spaces and dots (claude.ai connectors); comments
        # and blank lines in the repo file are ignored.
        self.write_repo_list("# connectors\nclaude.ai monday.com\n\nplugin:data:hex  # plugin\n")
        self.write_settings({"theme": "auto"})

        ccsync.install_mcp_denied()

        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(data["deniedMcpServers"],
                         [{"serverName": "claude.ai monday.com"},
                          {"serverName": "plugin:data:hex"}])
        self.assertEqual(data["theme"], "auto")  # Other keys are preserved.

    def test_keeps_existing_entries_and_adds_only_missing(self) -> None:
        # Hand-written entries (including URL-based ones) stay untouched and in
        # front; a name already present is not added a second time.
        self.write_repo_list("claude.ai Box\nplugin:vercel:vercel\n")
        self.write_settings({"deniedMcpServers": [
            {"serverUrl": "https://mcp.example.com/*"},
            {"serverName": "claude.ai Box"},
        ]})

        ccsync.install_mcp_denied()

        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(data["deniedMcpServers"],
                         [{"serverUrl": "https://mcp.example.com/*"},
                          {"serverName": "claude.ai Box"},
                          {"serverName": "plugin:vercel:vercel"}])

    def test_does_not_rewrite_when_nothing_is_missing(self) -> None:
        # The file is rewritten only when a name is actually missing, so the
        # user's own formatting of settings.json survives every install.
        self.write_repo_list("claude.ai Box\n")
        original = '{"deniedMcpServers": [ {"serverName": "claude.ai Box"} ]}'
        self.settings.write_text(original, encoding="utf-8")

        ccsync.install_mcp_denied()

        self.assertEqual(self.settings.read_text(encoding="utf-8"), original)

    def test_creates_settings_when_missing(self) -> None:
        self.write_repo_list("claude.ai Box\n")

        ccsync.install_mcp_denied()

        self.assertEqual(self.denied_names(), ["claude.ai Box"])

    def test_leaves_invalid_settings_untouched(self) -> None:
        # A settings.json that does not parse is never overwritten: losing the
        # user's whole configuration is far worse than a missing deny entry.
        self.write_repo_list("claude.ai Box\n")
        broken = '{"theme": "auto",'
        self.settings.write_text(broken, encoding="utf-8")

        ccsync.install_mcp_denied()

        self.assertEqual(self.settings.read_text(encoding="utf-8"), broken)

    def test_opt_out_environment_variable_skips_merge(self) -> None:
        self.write_repo_list("claude.ai Box\n")
        self.write_settings({"theme": "auto"})
        os.environ["CLAUDE_CONFIG_NO_MCP_DENY"] = "1"

        ccsync.install_mcp_denied()

        self.assertNotIn("deniedMcpServers",
                         json.loads(self.settings.read_text(encoding="utf-8")))

    def test_empty_or_missing_repo_list_changes_nothing(self) -> None:
        # No repo file at all (older checkouts) must be a no-op.
        self.write_settings({"theme": "auto"})

        ccsync.install_mcp_denied()

        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")),
                         {"theme": "auto"})


if __name__ == "__main__":
    unittest.main()
