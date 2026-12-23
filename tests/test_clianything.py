# this_file: tests/test_clianything.py
"""CLI-Anything uses only the pinned snapshot and isolated tool environments."""

import os
from pathlib import Path

import pytest
from fakes import executable

from clitwy.backends import clianything as cla
from clitwy.backends.base import Backend
from clitwy.core.errors import PrereqMissing, Unconfigured
from clitwy.core.models import Profile
from clitwy.core.paths import registry_dir
from clitwy.core.registry import records
from clitwy.runtimes import apps

backend = cla.CLIAnythingBackend()
PIN = "34f519533bc175d2fe287ab8316b0dd99bb9cc43"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in ("HOME", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "UV_CACHE_DIR"):
        monkeypatch.setenv(key, str(tmp_path / key))
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "legacy"))
    monkeypatch.setenv("PATH", os.environ["UV_TOOL_BIN_DIR"] + os.pathsep + os.environ["PATH"])
    return {p.id[4:]: p for p in backend.catalog_import(PIN)}


def test_snapshot(isolated):
    assert isinstance(backend, Backend)
    assert len(isolated) == 108
    assert sum("missing-harness" in p.tags for p in isolated.values()) == 11
    assert sum(p.install.kind == "bundle" for p in isolated.values()) == 5
    assert isolated["gimp"].license == "MIT"
    assert isolated["sketch"].install.kind == "manual"
    assert isolated["cc-switch"].launchers == ["cli-anything-ccswitch"]
    assert cla.command(isolated["gimp"], "install") == [
        "uv",
        "tool",
        "install",
        f"git+https://github.com/HKUDS/CLI-Anything.git@{PIN}#subdirectory=gimp/agent-harness",
    ]
    assert cla.command(isolated["tinyfish"], "install") == ["uv", "tool", "install", "cli-anything-tinyfish"]
    assert cla.command(isolated["feishu"], "install") == ["npm", "install", "-g", "@larksuite/cli"]
    assert cla.command(isolated["1password-cli"], "install") == ["brew", "install", "--cask", "1password-cli"]
    assert cla.command(isolated["slay_the_spire_ii"], "uninstall")[-1] == "cli-anything-slay-the-spire-ii"
    for p in isolated.values():
        if p.install.kind in ("harness", "package"):
            assert "cli-hub" not in cla.command(p, "install")
    with pytest.raises(Unconfigured):
        cla.command(isolated["jimeng"], "install")


def test_import_rejects_hostile_command():
    from pathlib import Path
    from runpy import run_path

    public_install = run_path(str(Path(__file__).parents[1] / "scripts/importers/clianything.py"))["public_install"]

    with pytest.raises(ValueError):
        public_install(
            {"name": "foo", "package_manager": "npm", "npm_package": "foo", "install_cmd": "npm install -g foo; id"}
        )


def test_bundle(isolated):
    plan = backend.install(isolated["3d-cad"], {"dry_run": True})
    assert plan.state == "succeeded"
    cmds = plan.events[-1].data["commands"]
    assert len(cmds) == 6 and cmds[0] == cla.command(isolated["blender"], "install")
    assert not records(registry_dir() / "clianything.json")


def test_platform_and_app(isolated, monkeypatch):
    monkeypatch.setattr(cla.sys, "platform", "darwin")
    with pytest.raises(PrereqMissing):
        backend.install(isolated["smithue-cli"], {})
    monkeypatch.setattr(apps, "detect", lambda name: apps.AppStatus(True, "/gimp", "3"))
    status = backend.status(isolated["gimp"], Profile(provider_id="cla:gimp"))
    assert not status.installed and status.health["app"] == {"installed": True, "path": "/gimp", "version": "3"}


def test_skill_sources(isolated, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("unexpected process")

    monkeypatch.setattr(cla.procs, "run", forbidden)
    with pytest.raises(Unconfigured, match="npx skills add"):
        backend.skill(isolated["feishu"])
    monkeypatch.setattr(cla, "_fetch", lambda url: url)
    assert f"/{PIN}/skills/cli-anything-gimp/SKILL.md" in backend.skill(isolated["gimp"]).markdown
    assert f"/{PIN}/cli-hub-meta-skill/SKILL.md" in backend.meta_skill().markdown


@pytest.mark.slow
@pytest.mark.network
def test_gimp_pinned_install(isolated):
    p = isolated["gimp"]
    profile = Profile(provider_id=p.id)
    assert backend.install(p, {}).state == "succeeded"
    assert backend.status(p, profile).installed
    assert "Usage: cli-anything-gimp" in backend.run(p, profile, ["--help"], capture=True).stdout
    assert "name: >-" in backend.skill(p).markdown
    assert backend.upgrade(p, {}).state == "succeeded"
    assert backend.uninstall(p, {}).state == "succeeded"
    assert not backend.status(p, profile).installed


def test_harness_json_auth_and_error(isolated, monkeypatch, tmp_path):
    import sys

    from clitwy.backends.clianything import runtime

    p = isolated["exa"]
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    profile = Profile(provider_id=p.id, env={"EXA_API_KEY": "test-credential"})
    tool = tmp_path / (p.launchers[0] + (".cmd" if os.name == "nt" else ""))
    harness = tmp_path / "harness.py"

    def create(package):
        harness.write_text(
            """
import os, sys, json
if sys.argv[1:] == ["--json", "ok"]:
    print(json.dumps({"key":os.environ["EXA_API_KEY"]}))
else:
    print('{"error":"unknown"}',file=sys.stderr)
    sys.exit(2)
"""
        )
        executable(tmp_path / p.launchers[0], f'exec "{Path(sys.executable).as_posix()}" "{harness.as_posix()}" "$@"')

    monkeypatch.setattr(runtime, "location", lambda p: tool if tool.is_file() else None)
    monkeypatch.setattr(runtime.uv, "list_tools", lambda: {"cli-anything-exa": "1"} if tool.exists() else {})
    monkeypatch.setattr(runtime.uv, "install", create)
    assert backend.install(p, {}).state == "succeeded"
    assert backend.install(p, {}).state == "succeeded"
    assert backend.auth_status(p, profile).state == "unknown"
    assert backend.auth_status(p, Profile(provider_id=p.id)).state == "unconfigured"
    result = backend.run(p, profile, ["ok"], capture=True)
    assert result.data == {"key": "[REDACTED]"} and "test-credential" not in result.stdout
    error = backend.run(p, profile, ["bad"], capture=True)
    assert error.data == {"error": "unknown"} and error.exit_code == 2
    with pytest.raises(Unconfigured, match="REPL"):
        backend.run(p, profile, [], capture=True)
    tool.write_text("changed")
    assert not backend.status(p, profile).installed
    assert backend.uninstall(p, {}).state == "failed"


@pytest.mark.parametrize(
    ("manager", "package"),
    [("cargo", "demo"), ("pipx", "foo"), ("npm", "@org/app"), ("brew", "example"), ("uv", "test")],
)
def test_manager_argv(isolated, manager, package):
    from clitwy.core.models import PackageInstall

    p = isolated["feishu"]
    p.install = PackageInstall(backend="clianything", kind="package", manager=manager, package=package)
    for action in ("install", "upgrade", "uninstall"):
        argv = cla.command(p, action)
        assert argv[0] == manager and argv[-1] == package
    with pytest.raises(ValueError):
        PackageInstall(backend="clianything", kind="package", manager=manager, package="name; echo invalid")


def test_receipt_must_match_owned_launcher(isolated):
    from clitwy.core.registry import write

    p = isolated["gimp"]
    write(registry_dir() / "clianything.json", {p.id: {"version": "1"}})
    assert not backend.status(p, Profile(provider_id=p.id)).installed
    p.launchers = ["cli-hub"]
    with pytest.raises(Unconfigured, match="Unsupported launcher"):
        cla.command(p, "install")
