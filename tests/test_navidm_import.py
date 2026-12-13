# this_file: tests/test_navidm_import.py
"""Exercise the maintainer refresh without npm, network access or vendor checkouts."""

import os
import runpy
import subprocess
from pathlib import Path

import pytest

importer = runpy.run_path(str(Path(__file__).parents[1] / "scripts/importers/navidm.py"))


def test_capture_uses_pinned_objects_and_private_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("NPM_TOKEN", "should-not-be-inherited")
    git("init", "-q")
    source = tmp_path / "source"
    source.write_text("pinned")
    git("add", "source")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "pin")
    pin = git("rev-parse", "HEAD")
    source.write_text("dirty")
    run = subprocess.run

    def execute(args: list[str], **kwargs) -> subprocess.CompletedProcess:
        if args[0] == "git":
            return run(args, **kwargs)
        env = kwargs["env"]
        root = kwargs["cwd"]
        assert "NPM_TOKEN" not in env
        assert root != tmp_path and root == Path(env["HOME"])
        assert root / "prefix" == Path(env["npm_config_prefix"])
        if args[:2] == ["npm", "ci"]:
            assert "--ignore-scripts" in args
            (root / "installed").touch()
        elif args == ["node", "node_modules/typescript/bin/tsc"]:
            assert (root / "installed").exists()
            (root / "source").rename(root / "index.js")
        else:
            assert args == ["node", "wise-cli", "agent-context", "--json"]
            return subprocess.CompletedProcess(args, 0, stdout=(root / "wise-cli").read_bytes())
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(subprocess, "run", execute)
    if os.name == "nt":
        # Windows runners may lack the privilege to create symbolic links.
        monkeypatch.setattr(Path, "symlink_to", lambda path, target: path.hardlink_to(path.parent / target))
    capture = importer["_capture"]
    assert capture(tmp_path, pin, "wise-cli", "index.js") == b"pinned"
    assert not (tmp_path / "installed").exists()
    with pytest.raises(FileNotFoundError):
        capture(tmp_path, pin, "wise-cli", "missing.js")


def test_capture_rejects_configured_settings_before_saving(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def output(args: list[str], **kwargs) -> str:
        return '{"name":"wise","bin":{"wise-cli":"index.js"},"license":"MIT","engines":{"node":">=22"}}'

    monkeypatch.setattr(subprocess, "check_output", output)
    provider = importer["_provider"]
    dirty = b'{"binaries":{"cli":"wise-cli"},"version":"1","settings":[{"secret":true,"value":"fixture"}]}'
    monkeypatch.setitem(provider.__globals__, "_capture", lambda *args: dirty)
    with pytest.raises(ValueError, match="Expected clean agent-context"):
        provider(tmp_path / "wise-mcp-cli", {"source_commit": "fixture", "version": "1"}, tmp_path, capture=True)
    assert not (tmp_path / "wise-cli.json").exists()
