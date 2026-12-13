# this_file: src/clitwy/gui/exposures.py
"""Prepare the agent matrix and previews using the CLI's exposure services."""

from hashlib import sha256

from clitwy.agents import skills
from clitwy.agents.base import client
from clitwy.agents.clients import CLIENTS
from clitwy.agents.skill_sources import SPECIAL
from clitwy.backends import resolve
from clitwy.core.catalog import load_catalog
from clitwy.core.errors import ClitwyError, WriteBlocked
from clitwy.core.models import Exposure
from clitwy.services import agent_service


def exposure_status(scope: str = "user", provider_id: str | None = None) -> dict:
    unavailable = []
    try:
        rows = agent_service.status(scope=scope)
    except (ClitwyError, OSError, ValueError):
        # Only repeat skill discovery per client when a configuration is unreadable.
        rows = []
        for agent in agent_service.list_agents(scope):
            name = agent["agent"]
            try:
                rows.extend(agent_service.status([name], scope))
            except (ClitwyError, OSError, ValueError):
                unavailable.append(name)
    if provider_id:
        rows = [row for row in rows if row["provider"] == provider_id]
    return {"exposures": rows, "unavailable_agents": unavailable}


def matrix(scope: str, provider_id: str) -> dict:
    catalog = load_catalog()
    if provider_id not in catalog:
        raise ValueError("Unknown provider")
    agents = agent_service.list_agents(scope)
    for row in agents:
        name = row["agent"]
        row["skills"] = bool(CLIENTS[name].skills)
        row["backup"] = any((client(name, scope).state / "backups").glob("*.json"))
    return {
        "agents": agents,
        **exposure_status(scope),
        "scope": scope,
        "provider_ids": sorted(catalog),
        "provider_id": provider_id,
        "supports_mcp": "mcp" in catalog[provider_id].kind,
    }


def exposure(action: str, data: dict[str, str]) -> tuple[dict, list[str]]:
    agent = data.get("agent", "")
    scope = data.get("scope", "user")
    if action == "restore" and data.get("confirm") == "yes":
        adapter = client(agent, scope)
        adapter.read_entries()
        adapter.restore()
        return {"message": "Latest MCP backup restored."}, ["agent", "restore", agent, "--scope", scope]
    if action not in {"preview", "apply"}:
        raise ValueError("Invalid agent action or missing confirmation")
    provider = data.get("provider", "")
    profile = data.get("profile", "")
    mode = data.get("mode", "")
    Exposure(provider_id=provider, agent=agent, mode=mode, profile=profile or "default")
    selection = {"provider": provider, "agent": agent, "mode": mode, "profile": profile, "scope": scope}
    args = ["agent", "expose", provider, "--to", agent, "--as", mode, "--scope", scope]
    if profile:
        args.extend(["--profile", profile])
    rows = agent_service.expose(provider, [agent], mode, scope=scope, profile=profile or None, dry_run=True)
    text = rows[0]["diff"]
    diff = text.rstrip() + "\n" if text else ""
    selection["digest"] = sha256((repr(selection) + text).encode()).hexdigest()
    if action == "preview":
        return {"selection": selection, "diff": diff}, [*args, "--dry-run"]
    if selection["digest"] != data.get("digest"):
        raise WriteBlocked("Preview changes again")
    agent_service.expose(provider, [agent], mode, scope=scope, profile=profile or None)
    return {"message": "Exposure updated."}, args


def skill_page(name: str, preview: bool) -> dict:
    catalog = load_catalog()
    doc = ""
    if preview and name:
        doc = skills.document(name if name in SPECIAL else resolve(name)).markdown
    return {
        "skills": skills.list_skills(catalog),
        "provider_ids": [*SPECIAL, *sorted(catalog)],
        "provider_id": name,
        "markdown": doc,
        "agents": ["shared", *(key for key, spec in CLIENTS.items() if spec.skills)],
    }


def change_skill(action: str, data: dict[str, str]) -> list[str]:
    name = data.get("provider", "")
    provider = name if name in SPECIAL else resolve(name)
    if name not in SPECIAL:
        name = provider.id
    if action == "sync":
        skills.sync(provider)
        return ["skill", "sync", "--name", name]
    agent = data.get("agent", "")
    scope = data.get("scope", "user")
    if action == "install":
        skills.install(provider, agent, scope)
    elif action == "rm":
        skills.remove(provider, agent, scope)
    else:
        raise ValueError("Invalid skill action")
    return ["skill", action, name, "--to", agent, "--scope", scope]
