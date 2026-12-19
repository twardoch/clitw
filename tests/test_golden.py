# this_file: tests/test_golden.py
"""Protect the offline clitwy 2.x command, API and packaging contracts."""

import configparser
import json
import re
import subprocess
import sys
import zipfile
from importlib.metadata import distribution
from pathlib import Path

import pytest

from clitwy import catalog
from clitwy.api import integration
from clitwy.cli import main

GOLDEN = Path(__file__).parent / "golden/2x"
POST_2X = {"mcx-fizen-apik", "mcx-fizen-company-apik", "mcx-fizen-mcpo"}
COMMANDS = [
    "",
    "info",
    "search",
    "catalog",
    "mcp",
    "mcp install",
    "mcp try",
    "mcp login",
    "openapi",
    "openapi install",
    "openapi try",
    "auth",
    "auth keys",
    "auth oauth",
    "check",
    "uninstall",
    "run",
    "groups",
    "doctor",
    *(f"groups {action}" for action in ("list", "all", "tag", "on", "off", "scan")),
]
ALIASES = [
    "mcxadmin-build-mcp",
    "mcxadmin-build-openapi",
    "mcxadmin-auth",
    "mcxadmin-auth keys",
    "mcxadmin-auth oauth",
    "mcxadmin-oauth",
    "tw-doctor",
    "tw-groups",
    *(f"tw-groups {action}" for action in ("list", "all", "tag", "on", "off", "scan")),
]


def compare(name: str, output: str) -> None:
    expected = (GOLDEN / name).read_bytes()
    if name.endswith(".json"):
        actual = json.loads(output)
        if name in {"catalog.json", "wheel.json"}:
            for launcher in POST_2X:
                assert actual.pop(launcher)
        assert json.loads(expected) == actual, name
    else:
        assert expected == output.encode(), name


@pytest.fixture
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("HOME", "USERPROFILE", "XDG_DATA_HOME", "CLITW_HOME", "PATH"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.setattr("clitwy.service_info.user_metadata_path", lambda: tmp_path / "envinfo.yaml")


@pytest.mark.usefixtures("isolated")
@pytest.mark.parametrize("command", [f"clitwy {cmd}".strip() for cmd in COMMANDS] + ALIASES)
def test_help(command: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    argv = [*command.split(), "--help"]
    monkeypatch.setattr(sys, "argv", argv)
    from importlib.metadata import EntryPoint

    from clitwy.shims import ALIASES as retired

    if argv[0] in retired:
        entry = EntryPoint(name=argv[0], value=retired[argv[0]], group="console_scripts")
    else:
        (entry,) = distribution("clitwy").entry_points.select(group="console_scripts", name=argv[0])
    try:
        status = entry.load()()
    except SystemExit as exc:
        status = exc.code
    assert status == 0
    # Python 3.12 argparse wraps usage differently and strips a space inside [SCHEME ].
    folder = (
        "help/py312"
        if sys.version_info[:2] == (3, 12)
        and command
        in {"clitwy", "clitwy mcp install", "clitwy openapi install", "mcxadmin-build-mcp", "mcxadmin-build-openapi"}
        else "help"
    )
    fixture = f"{folder}/{command.replace(' ', '-')}.txt"
    output = capsys.readouterr().out
    # Typer uses panels on the new root, groups and native commands. Preserve all
    # 2.x command, choice, argument and option names independently of wrapping.
    if command in {"clitwy", "clitwy mcp", "clitwy openapi", "clitwy catalog", "clitwy run", "clitwy uninstall"}:
        old = (GOLDEN / fixture).read_text()
        expected = set(re.findall(r"--[a-z-]+|-h\b|\bNAME\b", old))
        for choices in re.findall(r"\{([^}]+)\}", old):
            expected.update(choices.split(","))
        assert f"Usage: {command} " in output
        assert expected <= set(re.findall(r"[a-zA-Z-]+", output))
    elif command == "clitwy info":
        # The added coverage option reflows argparse's usage across Python versions.
        usage, body = output.split("\n\n", 1)
        assert "[--coverage]" in usage and "\n  --coverage " in body
        usage = " ".join(usage.replace("[--coverage]", "").split())
        compare(fixture, usage + "\n\n" + re.sub(r"^  --coverage .*\n", "", body, flags=re.MULTILINE))
    else:
        compare(fixture, output)


@pytest.mark.usefixtures("isolated")
@pytest.mark.parametrize("command", ["info mcx-octen-mcpk mcx-crates-io-apik", "search octen", "catalog"])
@pytest.mark.parametrize("fmt", ["json", "md"])
def test_listing(command: str, fmt: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([*command.split(), f"--{fmt}"]) == 0
    output = capsys.readouterr().out
    if command == "catalog" and fmt == "md":
        for launcher in POST_2X:
            output = re.sub(rf"^## {launcher}\n\n.+\n\n", "", output, flags=re.MULTILINE)
    compare(f"{command.split()[0]}.{fmt}", output)


@pytest.mark.usefixtures("isolated")
def test_python_api() -> None:
    compare("catalog.json", json.dumps(catalog(), indent=2) + "\n")
    modules = {kind: integration(kind).__name__ for kind in ("mcp", "openapi")}
    compare("integration.json", json.dumps(modules, indent=2) + "\n")


def test_launchers() -> None:
    from clitwy.core.catalog import load_catalog
    from clitwy.shims import ALIASES as retired

    scripts = {
        name
        for p in load_catalog(include_user=False).values()
        if p.backend in ("openapi", "mcp")
        for name in p.launchers
    }
    legacy = {name: "clitwy.cli:provider_main" for name in scripts}
    legacy.update(retired)
    legacy["clitwy"] = "clitwy.cli:main"
    compare("wheel.json", json.dumps(legacy, indent=2, sort_keys=True) + "\n")
    compare(
        "launchers.txt",
        "".join(f"{name}\n" for name in sorted(legacy.keys() - POST_2X) if legacy[name] == "clitwy.cli:provider_main"),
    )


def test_wheel_scripts(tmp_path: Path) -> None:
    subprocess.run(
        ["uv", "build", "--offline", "--wheel", "--out-dir", str(tmp_path)],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=120,
    )
    (wheel,) = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        (path,) = [name for name in archive.namelist() if name.endswith(".dist-info/entry_points.txt")]
        entries = configparser.ConfigParser(interpolation=None)
        entries.read_string(archive.read(path).decode())
    assert dict(entries["console_scripts"]) == dict.fromkeys(("clitwy", "mcx"), "clitwy.cli:main")
