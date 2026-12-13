# this_file: src/clitwy/agents/clients.py
"""Documented MCP and skill locations in src_docs/md/agents.md."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from clitwy.core.errors import WriteBlocked


@dataclass(frozen=True)
class Client:
    user: str
    project: str | None
    skills: str | None
    workspace_skills: str | None
    section: str = "mcpServers"

    def path(self, scope: str) -> Path:
        root = _root(scope)
        filename = self.user if scope == "user" else self.project
        if not filename:
            raise ValueError("This agent has no project MCP settings")
        if filename.startswith("@/"):
            root = _appdata()
            filename = filename[2:]
        path = root / filename
        if self.section == "mcp":
            for candidate in (path, root / ".opencode" / filename) if scope == "project" else (path,):
                for variant in (candidate, candidate.with_suffix(".jsonc")):
                    if variant.exists():
                        return variant
        return path


CLIENTS = {
    "claude-code": Client(".claude.json", ".mcp.json", ".claude/skills", ".claude/skills"),
    "claude-desktop": Client("@/Claude/claude_desktop_config.json", None, None, None),
    "codex": Client(".codex/config.toml", ".codex/config.toml", ".agents/skills", ".agents/skills", "mcp_servers"),
    "cursor": Client(".cursor/mcp.json", ".cursor/mcp.json", ".cursor/skills", ".cursor/skills"),
    "gemini": Client(".gemini/settings.json", ".gemini/settings.json", ".gemini/skills", ".gemini/skills"),
    "vscode": Client("@/Code/User/mcp.json", ".vscode/mcp.json", ".copilot/skills", ".github/skills", "servers"),
    "windsurf": Client(".codeium/windsurf/mcp_config.json", None, ".codeium/windsurf/skills", ".windsurf/skills"),
    "opencode": Client(
        ".config/opencode/opencode.json", "opencode.json", ".config/opencode/skills", ".opencode/skills", "mcp"
    ),
}


def _appdata() -> Path:
    if sys.platform == "win32":
        return Path(os.getenv("APPDATA") or Path.home() / "AppData/Roaming")
    return Path.home() / ("Library/Application Support" if sys.platform == "darwin" else ".config")


def _root(scope: str) -> Path:
    if scope not in ("user", "project"):
        raise ValueError("Scope must be user or project")
    return Path.home() if scope == "user" else Path.cwd()


def check_ancestors(path: Path, scope: str) -> None:
    """Reject redirected config directories below the selected home or workspace."""
    root = _root(scope)
    if scope == "user" and sys.platform == "win32" and not path.is_relative_to(root):
        root = _appdata()
    if not path.is_relative_to(root):
        raise WriteBlocked(f"Outside the {scope} directory: {path}")
    for part in path.parent.relative_to(root).parts:
        root = root / part
        if part == ".." or root.is_symlink() or root.is_junction():
            raise WriteBlocked(f"Refusing redirected directory {root}")
        if root.exists() and not root.is_dir():
            raise WriteBlocked(f"Expected a directory at {root}")


def definition(agent: str) -> Client:
    if agent not in CLIENTS:
        raise ValueError(f"Unknown agent: {agent}")
    return CLIENTS[agent]


def skill_dir(agent: str, scope: str = "user") -> Path:
    spec = definition("codex" if agent == "shared" else agent)
    path = spec.skills if scope == "user" else spec.workspace_skills
    if not path:
        raise ValueError(f"No watched skill directory for {agent}")
    return _root(scope) / path
