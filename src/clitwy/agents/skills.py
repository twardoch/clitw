# this_file: src/clitwy/agents/skills.py
"""Install agent skills with a per-destination ownership receipt."""

import os
from collections.abc import Mapping
from contextlib import nullcontext
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path

from clitwy.core.errors import WriteBlocked
from clitwy.core.fsutil import atomic, link_target, private_dir
from clitwy.core.models import Provider
from clitwy.core.paths import home, registry_dir
from clitwy.core.registry import install_lock, records, write

from .clients import check_ancestors, skill_dir
from .skill_sources import SPECIAL, document, slug

WINDOWS = os.name == "nt"


def _identity(provider: Provider | str) -> str:
    return provider if isinstance(provider, str) else provider.id


def _revision(provider: Provider | str) -> str:
    if isinstance(provider, str):
        from importlib.metadata import version

        return version("clitwy")
    return f"{provider.source.commit or ''}@{provider.source.version or ''}"


def _target(provider: Provider | str, agent: str, scope: str) -> Path:
    return skill_dir(agent, scope).absolute() / slug(_identity(provider)) / "SKILL.md"


def _source(path: Path) -> Path:
    return home() / "skills" / sha256(str(path).encode()).hexdigest() / "SKILL.md"


def _matches(path: Path, row: dict) -> bool:
    if path.parent.is_symlink() or not path.is_file() or path.is_symlink() != row["link"]:
        return False
    if row["link"] and Path(link_target(path)) != _source(path):
        return False
    return sha256(path.read_bytes()).hexdigest() == row["digest"]


def installed(provider: Provider | str, agent: str, scope: str = "user") -> bool:
    path = _target(provider, agent, scope)
    row = records(registry_dir() / "skills.json").get(str(path))
    return bool(row and row["provider"] == _identity(provider) and _matches(path, row))


def _publish(path: Path, data: bytes, previous: dict | None) -> bool:
    if previous and not previous["link"]:
        atomic(path, data)
        return False
    source = _source(path)
    private_dir(source.parent.parent)
    private_dir(source.parent)
    atomic(source, data)
    if not previous:
        try:
            path.symlink_to(source)
        except OSError:
            source.unlink()
            if not WINDOWS or path.is_symlink() or path.exists():
                raise
            atomic(path, data)
            return False
    return True


def _checked_row(path: Path, scope: str, name: str, rows: dict) -> dict | None:
    check_ancestors(path, scope)
    row = rows.get(str(path))
    if row:
        if row["provider"] != name or not _matches(path, row):
            raise WriteBlocked(f"Refusing to change modified skill {path}")
    elif path.parent.exists() or path.parent.is_symlink():
        raise WriteBlocked(f"Refusing to change unowned skill {path}")
    return row


def preflight(provider: Provider | str, agent: str, scope: str = "user") -> None:
    """Check all destinations before a multi-agent exposure writes its first file."""
    path = _target(provider, agent, scope)
    _checked_row(path, scope, _identity(provider), records(registry_dir() / "skills.json"))


def _change(provider: Provider | str, agent: str, scope: str, dry_run: bool, data: bytes | None) -> str:
    path = _target(provider, agent, scope)
    name = _identity(provider)
    registry = registry_dir() / "skills.json"
    with nullcontext() if dry_run else install_lock():
        rows = records(registry)
        row = _checked_row(path, scope, name, rows)
        if dry_run:
            old = path.read_bytes() if row else b""
            return "".join(
                unified_diff(
                    old.decode().splitlines(True), (data or b"").decode().splitlines(True), str(path), str(path)
                )
            )
        if data is None:
            if not row:
                return ""
            path.unlink()
            if row["link"]:
                _source(path).unlink()
            if not any(path.parent.iterdir()):
                path.parent.rmdir()
            del rows[str(path)]
            write(registry, rows)
            return f"- {path}"
        digest = sha256(data).hexdigest()
        if row and row["digest"] == digest and row["revision"] == _revision(provider):
            return ""
        if not row:
            path.parent.mkdir(parents=True, mode=0o700)
        link = _publish(path, data, row)
        rows[str(path)] = {
            "provider": name,
            "agent": agent,
            "scope": scope,
            "link": link,
            "digest": digest,
            "revision": _revision(provider),
        }
        write(registry, rows)
        return f"{'~' if row else '+'} {path}"


def install(provider: Provider | str, agent: str, scope: str = "user", dry_run: bool = False) -> str:
    return _change(provider, agent, scope, dry_run, document(provider).markdown.encode())


def remove(provider: Provider | str, agent: str, scope: str = "user", dry_run: bool = False) -> str:
    return _change(provider, agent, scope, dry_run, None)


def list_skills(providers: Mapping[str, Provider]) -> list[dict]:
    result = []
    for path, row in records(registry_dir() / "skills.json").items():
        name = row["provider"]
        provider = name if name in SPECIAL else providers.get(name)
        stale = not provider or _revision(provider) != row["revision"] or not _matches(Path(path), row)
        result.append({**row, "path": path, "stale": stale})
    return result


def sync(provider: Provider | str, *, dry_run: bool = False) -> list[str]:
    """Only update existing receipts in the current user or project scope."""
    changes = []
    for path, row in records(registry_dir() / "skills.json").items():
        if row["provider"] != _identity(provider):
            continue
        agent, scope = row["agent"], row["scope"]
        if Path(path) == _target(provider, agent, scope) and (diff := install(provider, agent, scope, dry_run)):
            changes.append(diff)
    return changes
