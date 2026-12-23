# this_file: tests/test_opencli_backend.py
"""Exercise the OpenCLI adapter against recorded envelopes and isolated installations."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from importlib.resources import files
from pathlib import Path

import pytest
import yaml

from clitwy.backends.base import Backend
from clitwy.backends.opencli import OpenCLIBackend, installed, runtime
from clitwy.core.errors import AuthRequired, BridgeUnavailable, NotInstalled, PrereqMissing, Unconfigured, WriteBlocked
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
        active = runtime.probe("npm", "prefix", "-g")
        if not active:
            raise PrereqMissing("npm")
        calls.append(argv[1:])
        if argv[1] == "i":
            put(runtime.entry(active), argv[-1].rpartition("@")[2])
        else:
            package = runtime.entry(argv[argv.index("--prefix") + 1]).parents[2]
            package.unlink() if package.is_symlink() else shutil.rmtree(package)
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


def test_install_when_nothing_exists_then_managed_until_last_site(sites: dict, npm: list, tmp_path: Path) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    runtime.change(second, "install")
    assert npm == [["i", "-g", f"@jackwener/opencli@{runtime.PIN['version']}"]]
    assert all(row["managed"] for row in receipts().values())
    runtime.change(first, "uninstall")
    assert len(npm) == 1
    runtime.change(second, "uninstall")
    assert npm[1:] == [removal(tmp_path / "npm")]


def test_upgrade_when_our_npm_copy_is_older_then_pin_but_never_downgrade(
    sites: dict, npm: list, tmp_path: Path
) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    runtime.change(second, "install")
    npm.clear()
    script = outdate(runtime.entry(str(tmp_path / "npm")))
    runtime.change(first, "install")
    assert npm == []
    runtime.change(first, "upgrade")
    assert len(npm) == 1 and {row["version"] for row in receipts().values()} == {runtime.PIN["version"]}
    put(script, "2.99.0")
    runtime.change(first, "upgrade")
    assert len(npm) == 1


def removal(prefix: Path) -> list[str]:
    return ["uninstall", "-g", "--prefix", os.path.realpath(prefix), "@jackwener/opencli"]


def receipts() -> dict:
    return runtime.records(runtime.registry_dir() / "opencli.json")


def bun(tmp_path: Path, version: str) -> Path:
    return put(tmp_path / "bun/install/global/node_modules" / runtime.opencli.MAIN, version)


def outdate(script: Path) -> Path:
    """Make our copy one that an earlier clitwy installed."""
    rows = {name: {**row, "version": "2.1.0"} for name, row in receipts().items()}
    runtime.write(runtime.registry_dir() / "opencli.json", rows)
    return put(script, "2.1.0")


def move_npm(monkeypatch: pytest.MonkeyPatch, prefix: str | None) -> None:
    """Let npm report another global prefix, or be missing."""

    def require(_: str) -> RuntimeReport:
        if not prefix:
            raise runtime.ClitwyError("npm missing")
        return RuntimeReport(available=True, details={"prefix": prefix})

    def probe(binary: str, *args: str) -> str | None:
        return prefix if binary == "npm" else runtime.opencli.version_of(Path(args[0]))

    monkeypatch.setattr(runtime, "probe", probe)
    monkeypatch.setattr(runtime.node, "require", require)


@pytest.mark.parametrize("action", ["install", "upgrade"])
def test_change_when_newer_bun_copy_exists_then_ours_is_kept_and_named_once(
    sites: dict, npm: list, tmp_path: Path, capsys: pytest.CaptureFixture[str], action: str
) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    runtime.change(second, "install")
    ours = runtime.entry(str(tmp_path / "npm"))
    bun(tmp_path, "2.99.0")
    runtime.change(first, action)
    assert capsys.readouterr() == ("", "")  # The second site still uses the npm copy.
    runtime.change(second, action)
    output = capsys.readouterr()
    assert output.out == "" and output.err.count("\n") == 1
    assert str(ours) in output.err
    assert "npm uninstall -g --prefix " in output.err and output.err.strip().endswith(" @jackwener/opencli")
    runtime.change(second, action)
    assert capsys.readouterr().err == ""
    assert not any(row["managed"] for row in receipts().values())
    for site in (first, second):
        runtime.change(site, "uninstall")
    assert len(npm) == 1 and ours.is_file()


def test_change_when_user_replaced_our_npm_copy_then_it_survives_everything(
    sites: dict, npm: list, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    theirs = put(runtime.entry(str(tmp_path / "npm")), "2.50.0")
    runtime.change(second, "install")
    assert not receipts()[second.id]["managed"]
    bun(tmp_path, "2.99.0")
    for action in ("upgrade", "uninstall"):
        for site in (first, second):
            runtime.change(site, action)
    assert theirs.is_file() and len(npm) == 1 and receipts() == {}
    assert capsys.readouterr().err == ""  # It is not ours to suggest removing.


def test_uninstall_when_an_unmanaged_record_uses_the_copy_then_it_is_kept(
    sites: dict, npm: list, tmp_path: Path
) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    copy = put(runtime.entry(str(tmp_path / "npm")), "2.50.0")
    runtime.change(second, "install")
    put(copy, runtime.PIN["version"])
    runtime.change(first, "uninstall")
    assert copy.is_file() and len(npm) == 1


@pytest.mark.parametrize("action", ["install", "upgrade"])
def test_change_when_npm_prefix_is_a_link_then_still_managed(
    sites: dict,
    npm: list,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    action: str,
) -> None:
    site, real, link = sites["hackernews"], tmp_path / "npm", tmp_path / "link"
    real.mkdir()
    link.symlink_to(real)
    move_npm(monkeypatch, str(link))
    runtime.change(site, "install")
    for prefix in (None, str(real)):  # Without an answer from npm the copy is found by its real path.
        move_npm(monkeypatch, prefix)
        runtime.change(site, action)
        assert receipts()[site.id]["managed"] and len(npm) == 1 and capsys.readouterr().err == ""
    runtime.change(site, "uninstall")
    assert npm[1:] == [removal(real)]


@pytest.mark.parametrize("action", ["install", "upgrade"])
@pytest.mark.parametrize("prefix", ["node22", None])
def test_change_when_npm_moved_or_is_missing_then_succeeds_and_keeps_our_copy(
    sites: dict,
    npm: list,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    action: str,
    prefix: str | None,
) -> None:
    site = sites["hackernews"]
    runtime.change(site, "install")
    ours = runtime.entry(str(tmp_path / "npm"))
    if prefix:
        put(runtime.entry(str(tmp_path / prefix)), "2.99.0")
    else:
        bun(tmp_path, "2.99.0")
    move_npm(monkeypatch, str(tmp_path / prefix) if prefix else None)
    runtime.change(site, action)
    assert not receipts()[site.id]["managed"] and ours.is_file() and len(npm) == 1
    assert str(ours) in capsys.readouterr().err


def test_install_when_npm_has_an_older_layout_then_refused_and_kept(sites: dict, npm: list, tmp_path: Path) -> None:
    package = runtime.entry(str(tmp_path / "npm")).parents[2]
    (package / "dist").mkdir(parents=True)
    (package / "dist/main.js").touch()  # OpenCLI 1.0 to 1.6
    (package / "package.json").write_text('{"name":"@jackwener/opencli","version":"1.5.0"}')
    with pytest.raises(Unconfigured, match="incompatible"):
        runtime.change(sites["hackernews"], "install")
    assert npm == [] and (package / "dist/main.js").is_file() and receipts() == {}


def test_install_when_npm_has_a_broken_link_then_refused(sites: dict, npm: list, tmp_path: Path) -> None:
    package = runtime.entry(str(tmp_path / "npm")).parents[2]
    package.parent.mkdir(parents=True)
    package.symlink_to(tmp_path / "missing", target_is_directory=True)
    with pytest.raises(Unconfigured, match="incompatible"):
        runtime.change(sites["hackernews"], "install")
    assert npm == [] and package.is_symlink()


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("action", ["upgrade", "uninstall"])
def test_change_when_prefix_link_moved_then_the_new_target_is_never_touched(
    sites: dict,
    npm: list,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    action: str,
    legacy: bool,
) -> None:
    site, old, new, link = sites["hackernews"], tmp_path / "node20", tmp_path / "node22", tmp_path / "current"
    old.mkdir()
    new.mkdir()
    link.symlink_to(old, target_is_directory=True)
    move_npm(monkeypatch, str(link))
    runtime.change(site, "install")
    if legacy:
        make_legacy(str(link))
    link.unlink()
    link.symlink_to(new, target_is_directory=True)
    theirs = put(runtime.entry(str(new)), runtime.PIN["version"])
    bun(tmp_path, "2.99.0")
    runtime.change(site, action)
    assert theirs.is_file()
    message = capsys.readouterr().err
    assert str(new) not in message and str(link) not in message
    if legacy:
        assert message == "" and len(npm) == 1
    elif action == "uninstall":  # Our copy is still where we put it.
        assert npm[1:] == [removal(old)] and message == ""
    else:
        assert len(npm) == 1 and str(old) in message


@pytest.mark.parametrize("legacy", [False, True])
def test_uninstall_when_user_linked_a_checkout_in_place_of_ours_then_it_is_kept(
    sites: dict, npm: list, tmp_path: Path, capsys: pytest.CaptureFixture[str], legacy: bool
) -> None:
    site = sites["hackernews"]
    runtime.change(site, "install")
    if legacy:
        make_legacy(str(tmp_path / "npm"))
    package = runtime.entry(str(tmp_path / "npm")).parents[2]
    shutil.rmtree(package)
    put(tmp_path / "checkout/dist/src/main.js", runtime.PIN["version"])
    package.symlink_to(tmp_path / "checkout", target_is_directory=True)
    runtime.change(sites["github"], "install")
    assert not receipts()[sites["github"].id]["managed"]
    runtime.change(sites["github"], "uninstall")
    runtime.change(site, "uninstall")
    assert package.is_symlink() and len(npm) == 1 and receipts() == {} and capsys.readouterr().err == ""


def test_uninstall_when_another_record_spells_the_path_differently_then_it_is_kept(
    sites: dict, npm: list, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    other = tmp_path / "NPM"
    if not other.exists():  # On a case-sensitive disk, use a link as the other spelling.
        other.symlink_to(tmp_path / "npm", target_is_directory=True)
    rows = receipts()
    script = str(runtime.entry(str(other)))
    rows[second.id] = {"prefix": str(other), "version": runtime.PIN["version"], "managed": False, "script": script}
    runtime.write(runtime.registry_dir() / "opencli.json", rows)
    runtime.change(first, "uninstall")
    assert len(npm) == 1 and Path(script).is_file()


@pytest.mark.parametrize("prefix", ["node22", None])
def test_uninstall_when_npm_moved_or_is_missing_then_never_blocked(
    sites: dict,
    npm: list,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    prefix: str | None,
) -> None:
    site = sites["hackernews"]
    ours = runtime.entry(str(tmp_path / "npm"))
    runtime.change(site, "install")
    move_npm(monkeypatch, str(tmp_path / prefix) if prefix else None)
    runtime.change(site, "uninstall")
    assert receipts() == {}
    message = capsys.readouterr().err
    if prefix:
        assert npm[1:] == [removal(tmp_path / "npm")] and not ours.exists() and message == ""
    else:
        assert len(npm) == 1 and ours.is_file() and message.count("\n") == 1 and str(ours) in message


def test_uninstall_when_user_replaced_ours_and_npm_is_missing_then_only_the_record_goes(
    sites: dict, npm: list, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    site = sites["hackernews"]
    runtime.change(site, "install")
    theirs = put(runtime.entry(str(tmp_path / "npm")), "2.50.0")
    move_npm(monkeypatch, None)
    runtime.change(site, "uninstall")
    assert theirs.is_file() and receipts() == {} and capsys.readouterr().err == ""


def test_change_when_receipt_is_from_an_older_clitwy_then_kept_and_named(
    sites: dict, npm: list, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second = sites["hackernews"], sites["github"]
    runtime.change(first, "install")
    make_legacy(str(tmp_path / "npm"))
    ours = outdate(runtime.entry(str(tmp_path / "npm")))
    assert installed(first, receipts()[first.id])
    runtime.change(second, "install")
    runtime.change(first, "upgrade")  # Without proof it is not replaced either.
    runtime.change(first, "uninstall")
    assert capsys.readouterr().err == ""
    runtime.change(second, "uninstall")
    assert len(npm) == 1 and ours.is_file() and receipts() == {}
    assert str(ours) in capsys.readouterr().err


def make_legacy(prefix: str) -> None:
    """Write receipts as clitwy 3.2 did, with the prefix that npm reported."""
    rows = {k: {"prefix": prefix, "version": v["version"], "managed": True} for k, v in receipts().items()}
    runtime.write(runtime.registry_dir() / "opencli.json", rows)


def test_upgrade_when_ours_is_old_and_npm_moved_then_installs_there_and_keeps_both(
    sites: dict, npm: list, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    site, moved = sites["hackernews"], str(tmp_path / "node22")
    runtime.change(site, "install")
    ours = outdate(runtime.entry(str(tmp_path / "npm")))
    move_npm(monkeypatch, moved)
    runtime.change(site, "upgrade")
    row = receipts()[site.id]
    assert row["managed"] and row["prefix"] == os.path.realpath(moved) and row["version"] == runtime.PIN["version"]
    assert ours.is_file() and str(ours) in capsys.readouterr().err
