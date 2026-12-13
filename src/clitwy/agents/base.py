# this_file: src/clitwy/agents/base.py
"""Plan edits against an exact snapshot and protect foreign entries."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path

import tomlkit

from clitwy.core import registry
from clitwy.core.errors import WriteBlocked
from clitwy.core.fsutil import atomic, private_dir

from .clients import check_ancestors, definition
from .editor import Document


@dataclass(frozen=True)
class Diff:
    path: Path
    text: str
    before: str | None = field(repr=False)
    after: str | None = field(repr=False)
    owners: dict = field(repr=False)
    updated: dict = field(repr=False)


def _preview(path: Path, name: str, old: dict | None, new: dict | None) -> str:
    # Never include unrelated settings or secrets in diff context.
    def lines(entry: dict | None) -> list[str]:
        if entry is None:
            return []
        if path.suffix == ".toml":
            return tomlkit.dumps({"mcp_servers": {name: entry}}).splitlines(True)
        return (json.dumps({name: entry}, indent=2) + "\n").splitlines(True)

    return "".join(unified_diff(lines(old), lines(new), str(path), str(path)))


@dataclass(frozen=True)
class AgentClient:
    path: Path
    section: str
    scope: str

    @property
    def state(self) -> Path:
        return registry.registry_dir() / "agents" / sha256(str(self.path).encode()).hexdigest()

    def detect(self) -> bool:
        return self.path.is_file()

    def launcher(self, provider: str, profile: str | None = None) -> dict:
        args = ["serve", provider]
        if profile is not None:
            args.extend(["--profile", profile])
        if self.section == "mcp":
            return {"type": "local", "command": ["clitwy", *args]}
        prefix = {"type": "stdio"} if self.section == "servers" else {}
        return {**prefix, "command": "clitwy", "args": args}

    def _read(self) -> str | None:
        check_ancestors(self.path, self.scope)
        if self.path.is_symlink():
            raise WriteBlocked(f"Refusing symlink {self.path}")
        try:
            return self.path.read_bytes().decode()
        except FileNotFoundError:
            return None

    def read_entries(self) -> dict:
        return Document(self._read() or "", self.section).entries

    def owners(self) -> dict:
        return registry.records(self.state / "owned.json")

    def plan(self, name: str, entry: dict | None) -> Diff:
        if not name.startswith("clitwy-"):
            raise ValueError("Missing clitwy ownership marker")
        before = self._read()
        doc = Document(before or "", self.section)
        owners = self.owners()
        updated = owners.copy()
        old = doc.entries.get(name)
        if name in doc.entries and (name not in owners or old != owners[name]):
            if entry is not None:
                raise WriteBlocked(f"Foreign or edited server {name} in {self.path}")
            return Diff(self.path, "", before, before, owners, updated)
        if entry is None:
            updated.pop(name, None)
        else:
            updated[name] = entry
        text = _preview(self.path, name, old, entry)
        after = doc.edit(name, entry) if text else before
        if text:
            Document(after, self.section)
        return Diff(self.path, text, before, after, owners, updated)

    def apply(self, diff: Diff, backup: bool = True) -> str | None:
        with registry.install_lock():
            if diff.path != self.path or self._read() != diff.before or self.owners() != diff.owners:
                raise WriteBlocked("Agent settings changed. Preview the changes again.")
            stamp = None
            if diff.before != diff.after:
                if backup:
                    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
                    saved = {"source": diff.before, "owners": diff.owners}
                    atomic(private_dir(self.state / "backups") / f"{stamp}.json", json.dumps(saved))
                if diff.after is None:
                    self.path.unlink()
                else:
                    atomic(self.path, diff.after)
            if diff.updated != diff.owners:
                registry.write(self.state / "owned.json", diff.updated)
            return stamp

    def remove(self, name: str, owned_only: bool = True) -> str | None:
        if not owned_only:
            raise WriteBlocked("Cannot remove foreign servers")
        return self.apply(self.plan(name, None))

    def restore(self, at: str | None = None) -> str:
        with registry.install_lock():
            candidates = sorted((self.state / "backups").glob("*.json"))
            if at is not None:
                candidates = [p for p in candidates if p.stem == at]
            if not candidates:
                raise ValueError(f"No matching backup for {self.path}")
            snapshot = registry.records(candidates[-1])
            self.apply(Diff(self.path, "", self._read(), snapshot["source"], self.owners(), snapshot["owners"]))
            return candidates[-1].stem


def client(agent: str, scope: str = "user") -> AgentClient:
    spec = definition(agent)
    return AgentClient(spec.path(scope), spec.section, scope)
