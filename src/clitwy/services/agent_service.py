# this_file: src/clitwy/services/agent_service.py
"""Expose MCP servers and skills without importing client credentials."""

import json
import re
from collections import Counter
from pathlib import Path

from clitwy.agents import skills
from clitwy.agents.base import client
from clitwy.agents.clients import CLIENTS, definition, skill_dir
from clitwy.agents.shim import native_entry
from clitwy.agents.skill_sources import SPECIAL
from clitwy.backends import resolve
from clitwy.core.catalog import load_catalog
from clitwy.core.errors import Unconfigured
from clitwy.core.models import Provider
from clitwy.secrets.profiles import get_profile


def _agents(agents: list[str] | None, scope: str) -> list[str]:
    if scope not in ("user", "project"):
        raise ValueError("Scope must be user or project")
    if agents is None:
        return [agent for agent, spec in CLIENTS.items() if scope == "user" or spec.project]
    if not agents:
        raise ValueError("Select an agent")
    for agent in agents:
        definition(agent)
    return list(dict.fromkeys(agents))


def list_agents(scope: str = "user") -> list[dict]:
    rows = []
    for agent in _agents(None, scope):
        adapter = client(agent, scope)
        rows.append({"agent": agent, "path": str(adapter.path), "detected": adapter.detect()})
    return rows


def _name(provider: str) -> str:
    return "clitwy-" + provider.replace(":", "-")


def _entry(provider: Provider | str, agent: str, scope: str, profile: str | None) -> dict:
    if isinstance(provider, str) or "mcp" not in provider.kind:
        raise Unconfigured("This provider supports skill exposure only")
    selected = get_profile(provider.id, profile)
    native = None if selected.env else native_entry(provider, agent, selected.name)
    return native or client(agent, scope).launcher(provider.id, selected.name)


def expose(
    name: str,
    agents: list[str],
    mode: str = "mcp",
    *,
    scope: str = "user",
    profile: str | None = None,
    dry_run: bool = False,
) -> list[dict]:
    if mode not in ("mcp", "skill", "both", "none"):
        raise ValueError("Choose mcp, skill, both or none")
    provider = name if name in SPECIAL else resolve(name)
    identity = provider if isinstance(provider, str) else provider.id
    plans = []
    for agent in _agents(agents, scope):
        adapter = client(agent, scope)
        entry = _entry(provider, agent, scope, profile) if mode in ("mcp", "both") else None
        change = adapter.plan(_name(identity), entry)
        action = None
        if mode in ("skill", "both"):
            action = skills.install
        elif definition(agent).skills and skills.installed(provider, agent, scope):
            action = skills.remove
        if action:
            skills.preflight(provider, agent, scope)
        plans.append((agent, adapter, change, action))
    rows = []
    for agent, adapter, change, action in plans:
        skill = action(provider, agent, scope, dry_run) if action else ""
        stamp = None if dry_run else adapter.apply(change)
        rows.append({"agent": agent, "provider": identity, "mode": mode, "diff": change.text + skill, "backup": stamp})
    return rows


def unexpose(name: str, agents: list[str], *, scope: str = "user", dry_run: bool = False) -> list[dict]:
    return expose(name, agents, "none", scope=scope, dry_run=dry_run)


def _profile(entry: dict) -> str:
    args = entry.get("args", entry.get("command", []))
    return args[-1] if isinstance(args, list) and "--profile" in args else "default"


def status(agents: list[str] | None = None, scope: str = "user") -> list[dict]:
    catalog = load_catalog()
    installed = skills.list_skills(catalog)
    rows = []
    for agent in _agents(agents, scope):
        adapter = client(agent, scope)
        owners, entries = adapter.owners(), adapter.read_entries()
        documents = {
            row["provider"]: row
            for row in installed
            if row["agent"] == agent
            and row["scope"] == scope
            and Path(row["path"]).parent.parent == skill_dir(agent, scope)
        }
        servers = {key: owners[_name(key)] for key in catalog if _name(key) in owners}
        for key in sorted(servers.keys() | documents.keys()):
            mode = "both" if key in documents and key in servers else "skill" if key in documents else "mcp"
            drift = key in servers and entries.get(_name(key)) != servers[key]
            rows.append(
                {
                    "agent": agent,
                    "provider": key,
                    "profile": _profile(servers.get(key, {})),
                    "mode": mode,
                    "drift": drift or documents.get(key, {}).get("stale", False),
                }
            )
    return rows


def sync(agents: list[str] | None = None, scope: str = "user", dry_run: bool = False) -> list[dict]:
    changes = []
    for row in status(agents, scope):
        changes.extend(
            expose(row["provider"], [row["agent"]], row["mode"], profile=row["profile"], scope=scope, dry_run=dry_run)
        )
    return changes


def _server(name: str, entry: object) -> tuple[str, bool]:
    if not isinstance(entry, dict):
        return name, False
    command = entry.get("command")
    args = command if isinstance(command, list) else [command]
    if isinstance(entry.get("args"), list):
        args = args + entry["args"]
    if args[:2] == ["clitwy", "serve"] and len(args) > 2 and isinstance(args[2], str):
        return args[2], False
    for part in args:
        if isinstance(part, str) and (match := re.fullmatch(r"(?:@thenavidm/)?([\w-]+)-mcp(?:-cli)?(?:@[^/]+)?", part)):
            return f"navidm:{match[1]}", True
    return json.dumps(entry.get("url") or entry.get("httpUrl") or args, sort_keys=True), False


def doctor(agents: list[str] | None = None, scope: str = "user") -> list[dict]:
    reports = []
    for agent in _agents(agents, scope):
        adapter = client(agent, scope)
        owners, entries = adapter.owners(), adapter.read_entries()
        identities = {name: _server(name, entry) for name, entry in entries.items()}
        counts = Counter(key for key, _ in identities.values())
        for name, (key, slipway) in identities.items():
            foreign = name not in owners or entries[name] != owners[name]
            if foreign or counts[key] > 1:
                reports.append(
                    {"agent": agent, "name": name, "foreign": foreign, "duplicate": counts[key] > 1, "slipway": slipway}
                )
    return reports
