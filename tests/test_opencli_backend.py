# this_file: tests/test_opencli_backend.py
"""Exercise the OpenCLI adapter against recorded envelopes and isolated installations."""

import json
import os
import subprocess
import sys
import tomllib
from importlib.resources import files
from pathlib import Path

import pytest
import yaml

from clitwy.backends.base import Backend
from clitwy.backends.opencli import OpenCLIBackend, installed, runtime
from clitwy.core.errors import AuthRequired, BridgeUnavailable, NotInstalled, Unconfigured, WriteBlocked
from clitwy.core.models import Profile, Provider, RunResult, RuntimeReport

FIX = Path(__file__).parent / "fixtures/opencli"
backend = OpenCLIBackend()


@pytest.fixture(scope="module")
def sites() -> dict[str, Provider]:
    assert isinstance(backend, Backend)
    return {p.install.site: p for p in backend.catalog_import("2.2.0")}


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("OPENCLI_CONFIG_DIR", str(tmp_path / ".opencli"))
    monkeypatch.setenv("npm_config_prefix", str(tmp_path / "npm"))
    monkeypatch.setenv("BUN_INSTALL", str(tmp_path / "bun"))


def test_command_when_bun_follows_app_shim_then_select_pinned_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shim = tmp_path / "app"
    shim.mkdir()
    (shim / "opencli").write_text("app shim")
    (shim / "opencli").chmod(0o755)
    bun = tmp_path / "custom" / "bin"
    bun.mkdir(parents=True)
    package = bun.parent / "install/global/node_modules/@jackwener/opencli"
    script = package / "dist/src/main.js"
    script.parent.mkdir(parents=True)
    script.touch(mode=0o755)
    (bun / "opencli").symlink_to(script)
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, (shim, bun))))
    prefix = str(tmp_path / "npm")
    monkeypatch.setattr(runtime.opencli, "_node", lambda: "node")
    monkeypatch.setattr(runtime, "probe", lambda *_: prefix)
    manifest = package / "package.json"
    for data in ("invalid", "null", '{"name":"@jackwener/opencli","version":"0.0.1"}'):
        manifest.write_text(data)
        with pytest.raises(NotInstalled):
            runtime.command()
    manifest.write_text(json.dumps({"name": runtime.PIN["npm"], "version": runtime.PIN["version"]}))
    assert runtime.command() == ["node", str(script.resolve())]
    monkeypatch.setattr(runtime, "probe", lambda *_: None)
    assert runtime.command() == ["node", str(script.resolve())]
    npm = runtime.entry(prefix)
    npm.parent.mkdir(parents=True)
    npm.touch()
    monkeypatch.setattr(runtime, "probe", lambda *_: prefix)
    assert runtime.command() == ["node", str(npm)]
    manifest.write_text(json.dumps({"name": runtime.PIN["npm"], "version": "2.99.0"}))
    assert runtime.command() == ["node", str(script.resolve())]  # A newer copy wins over the pinned one.


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    binary = tmp_path / "opencli"
    binary.write_text("""#!/usr/bin/env python3
import sys, json, os
from pathlib import Path
Path(os.environ['HOME'], 'argv').write_text(json.dumps(sys.argv[1:]))
print(json.dumps({'ok':True, 'data':[{'site':'github','status':'logged_in'}]}))
sys.exit(int(os.getenv('OPENCLI_TEST_EXIT','0')))
""")
    binary.chmod(0o755)
    monkeypatch.setattr(runtime, "command", lambda: [sys.executable, str(binary)])
    return tmp_path / "argv"


def test_access_and_login(sites: dict, fake: Path) -> None:
    site = sites["github"]
    profile = Profile(provider_id=site.id, opencli_profile="work")
    for argv in (["login"], ["unknown"], ["--help", "login"], []):
        with pytest.raises(WriteBlocked):
            backend.run(site, profile, argv, capture=True)
    assert not fake.exists()
    assert backend.auth_status(site, profile).state == "authenticated"
    assert backend.auth_login(site, profile, {}).state == "succeeded"
    assert json.loads(fake.read_bytes()) == ["--profile", "work", "github", "login", "-f", "json"]
    profile.options["allow_write"] = True
    assert backend.run(site, profile, ["login"], capture=True).data[0]["site"] == "github"


@pytest.mark.parametrize(("exit_code", "error"), [(77, AuthRequired), (69, BridgeUnavailable)])
def test_run_errors(sites: dict, fake: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int, error: type) -> None:
    site = sites["hackernews"]
    monkeypatch.setenv("OPENCLI_TEST_EXIT", str(exit_code))
    with pytest.raises(error):
        backend.run(site, Profile(provider_id=site.id), ["top"], capture=True)


def test_plugin_aliases(fake: Path) -> None:
    for action, expected in (("ls", "list"), ("rm", "uninstall"), ("update", "update")):
        backend.plugin(action, [] if action == "ls" else ["flow"])
        assert json.loads(fake.read_bytes())[:2] == ["plugin", expected]


def test_catalog_fallback_and_status(sites: dict, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    site = sites["github"]
    config = tmp_path / ".opencli"
    config.mkdir()
    (config / "plugins.lock.json").write_text('{"flow":{"source":{"path":"PRIVATE"}}}')
    doctor = json.loads((FIX / "doctor.json").read_bytes())["data"]
    doctor.update(
        daemonFlaky=True,
        daemonStale=True,
        extensionFlaky=True,
        extensionOutdated=True,
        adapterShadows=[{"name": "github/login"}],
    )
    pages = [
        {"commands": [{"command": "github custom", "access": "read"}], "nextOffset": 1},
        {"commands": [{"command": "flow gen", "access": "write"}]},
    ]

    def invoke(args: list, **kwargs: object) -> RunResult:
        if "--catalog" in args:
            return RunResult(exit_code=2, data=json.loads((FIX / "list-catalog-error.json").read_bytes()))
        if args[0] == "doctor":
            if "-f" in args:
                return RunResult(exit_code=2, data=json.loads((FIX / "doctor-format-error.json").read_bytes()))
            return RunResult(exit_code=0, data=doctor)
        return RunResult(exit_code=0, data=pages[int(args[args.index("--offset") + 1])])

    monkeypatch.setattr(runtime, "invoke", invoke)
    state = backend.status(site, Profile(provider_id=site.id))
    assert state.health["plugins"] == ["flow"] and "PRIVATE" not in state.model_dump_json()
    assert all(state.health[k] == v for k, v in doctor.items())
    assert [r["origin"] for r in state.health["adapters"]] == ["user", "plugin"]
    assert not state.installed


def test_setup_extension(monkeypatch: pytest.MonkeyPatch) -> None:
    opened = []
    states = iter([False, True])
    monkeypatch.setattr(runtime.webbrowser, "open", opened.append)
    monkeypatch.setattr(runtime.time, "sleep", lambda delay: None)
    monkeypatch.setattr(runtime, "doctor", lambda: {"extensionConnected": next(states)})
    assert backend.setup_extension()["extensionConnected"]
    assert len(opened) == 1 and "ildkmabpimmkaediidaifkhjpohdnifk" in opened[0]


def test_skill(sites: dict) -> None:
    doc = backend.skill(sites["github"])
    assert yaml.safe_load(doc.markdown.split("---")[1])["name"] == doc.name
    assert "login" in doc.markdown and "write" in doc.markdown


@pytest.mark.node
def test_node_install_and_run(sites: dict, tmp_path: Path) -> None:
    site = sites["hackernews"]
    assert backend.install(site, {}).state == "succeeded"
    assert backend.upgrade(site, {}).state == "succeeded"
    assert runtime.invoke(["--version"]).stdout.strip() == runtime.PIN["version"]
    assert backend.upstream_skill("opencli-usage").markdown.startswith("---")
    assert backend.run(site, Profile(provider_id=site.id), ["top"], capture=True).data[0]["title"]
    other = sites["github"]
    assert backend.install(other, {}).state == "succeeded"
    assert backend.uninstall(other, {}).state == "succeeded"
    assert runtime.invoke(["--version"]).stdout.strip() == runtime.PIN["version"]
    assert backend.uninstall(site, {}).state == "succeeded"
    assert not (tmp_path / "npm/bin/opencli").exists()


@pytest.mark.node
@pytest.mark.network
def test_vexy_when_installed_then_discover_and_guard_commands(sites: dict, tmp_path: Path) -> None:
    pins = tomllib.loads(files("clitwy").joinpath("catalog/pins.toml").read_text(encoding="utf-8"))
    revision = pins["opencli-plugins"]["vexy-opencli-plugins"]["source_commit"]
    repo = "https://github.com/vexyart/vexy-opencli-plugins.git"
    plugin = tmp_path / "vexy"
    subprocess.run(["git", "clone", "--no-checkout", repo, plugin], check=True, timeout=90)
    subprocess.run(["git", "checkout", "--detach", revision], cwd=plugin, check=True, timeout=30)
    assert backend.install(sites["hackernews"], {}).state == "succeeded"
    links = tmp_path / ".opencli/clis"
    links.mkdir(parents=True, exist_ok=True)
    (links / "vexy").symlink_to(plugin)
    rows = backend.commands()
    assert len({r["site"] for r in rows}) == 85
    assert len(rows) == 228
    assert {(r["site"], r["name"]) for r in rows if r["access"] == "write"} == {
        ("vexy-saldeo", "contractor-add"),
        ("vexy-saldeo", "contractor-update"),
        ("vexy-saldeo", "document-fill"),
    }
    assert backend.run_plugin("vexy-openai", "invoices", ["--help"]).data["access"] == "read"
    with pytest.raises(WriteBlocked, match="--allow-write"):
        backend.run_plugin("vexy-saldeo", "contractor-add", ["--help"])
    (links / "vexy").unlink()
    assert backend.commands() == []
    with pytest.raises(Unconfigured, match="no plugin command"):
        backend.plugin("ls", [])


def test_read_when_runtime_shadows_builtin_then_blocked(sites: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    site = sites["hackernews"]
    calls = []

    def invoke(args: list, **kwargs: object) -> RunResult:
        calls.append(args)
        return RunResult(exit_code=0, data={"access": "write"})

    monkeypatch.setattr(runtime, "invoke", invoke)
    with pytest.raises(WriteBlocked):
        backend.run(site, Profile(provider_id=site.id), ["top"], capture=True)
    assert calls == [["hackernews", "top", "--help", "-f", "json"]]


def test_extension_timeout() -> None:
    with pytest.raises(BridgeUnavailable, match="OPENCLI_CDP_ENDPOINT"):
        backend.setup_extension(timeout=0)


def test_native_catalog_and_failed_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [{"site": "test", "name": "read", "origin": "user"}]
    monkeypatch.setattr(runtime, "invoke", lambda *a, **kw: RunResult(exit_code=0, data=rows))
    assert runtime.adapters() == rows
    monkeypatch.setattr(runtime, "invoke", lambda *a, **kw: RunResult(exit_code=2, data={"error": {"code": "other"}}))
    with pytest.raises(runtime.ClitwyError):
        runtime.adapters()


def test_installed_when_receipt_or_npm_package_changes(
    sites: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "invoke", lambda *a, **k: pytest.fail("Offline check invoked OpenCLI"))
    site = sites["github"]
    row = {"prefix": str(tmp_path), "version": "2.1.0", "managed": True}
    entry = runtime.entry(row["prefix"])
    entry.parent.mkdir(parents=True)
    package = entry.parents[2] / "package.json"
    package.write_text('{"name":"@jackwener/opencli","version":"2.1.0"}')
    assert not installed(site, row)
    entry.touch()
    assert installed(site, row)
    assert installed(site, row | {"managed": False})
    for invalid in [None, [], {}, row | {"managed": 1}, row | {"version": ""}, row | {"prefix": True}]:
        assert not installed(site, invalid)
    for data in ["", "[]", '{"name":"@jackwener/opencli","version":"3.0.0"}', '{"name":"other","version":"2.1.0"}']:
        package.write_text(data)
        assert not installed(site, row)


@pytest.fixture
def npm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """A machine with npm and no OpenCLI. Records npm calls instead of running them."""
    prefix, calls = tmp_path / "npm", []
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    monkeypatch.setattr(runtime.opencli, "_node", lambda: "node")

    def probe(binary: str, *args: str) -> str | None:
        return str(prefix) if binary == "npm" else runtime.opencli.version_of(Path(args[0]))

    def run(argv: list[str], **_: object) -> RunResult:
        calls.append(argv[1:])
        if argv[1] == "i":
            put(runtime.entry(str(prefix)), argv[-1].rpartition("@")[2])
        else:
            runtime.entry(str(prefix)).unlink()
        return RunResult(exit_code=0)

    monkeypatch.setattr(runtime, "probe", probe)
    monkeypatch.setattr(runtime.procs, "run", run)
    monkeypatch.setattr(
        runtime.node, "require", lambda _: RuntimeReport(available=True, details={"prefix": str(prefix)})
    )
    return calls


def put(script: Path, version: str) -> Path:
    script.parent.mkdir(parents=True, exist_ok=True)
    script.touch()
    package = {"name": "@jackwener/opencli", "version": version}
    (script.parents[2] / "package.json").write_text(json.dumps(package))
    return script


@pytest.mark.parametrize("version", ["2.1.0", "2.99.0"])
def test_install_when_bun_copy_exists_then_npm_is_never_used(
    sites: dict, npm: list, tmp_path: Path, version: str
) -> None:
    script = put(tmp_path / "bun/install/global/node_modules" / runtime.opencli.MAIN, version)
    site = sites["hackernews"]
    for action in ("install", "upgrade"):
        runtime.change(site, action)
        assert installed(site, receipts()[site.id])
    assert runtime.command() == ["node", str(script)]
    put(script, "2.100.0")  # The owner upgrades it.
    assert installed(site, receipts()[site.id])
    runtime.change(site, "uninstall")
    assert npm == [] and script.is_file() and receipts() == {}


def test_install_when_nothing_exists_then_managed_until_last_site(sites: dict, npm: list) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    runtime.change(second, "install")
    assert npm == [["i", "-g", f"@jackwener/opencli@{runtime.PIN['version']}"]]
    assert all(row["managed"] for row in receipts().values())
    runtime.change(first, "uninstall")
    assert len(npm) == 1
    runtime.change(second, "uninstall")
    assert npm[1:] == [["uninstall", "-g", "@jackwener/opencli"]]


def test_upgrade_when_our_npm_copy_is_older_then_pin_but_never_downgrade(
    sites: dict, npm: list, tmp_path: Path
) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    runtime.change(second, "install")
    npm.clear()
    script = put(runtime.entry(str(tmp_path / "npm")), "2.1.0")
    runtime.change(first, "install")
    assert npm == []
    runtime.change(first, "upgrade")
    assert len(npm) == 1 and {row["version"] for row in receipts().values()} == {runtime.PIN["version"]}
    put(script, "2.99.0")
    runtime.change(first, "upgrade")
    assert len(npm) == 1


def receipts() -> dict:
    return runtime.records(runtime.registry_dir() / "opencli.json")
