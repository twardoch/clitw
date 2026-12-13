# this_file: tests/test_runtimes.py
"""Local probes use fake executables and isolated installation directories."""

from pathlib import Path
from zipfile import ZipFile

import pytest

from clitwy.core.errors import ClitwyError, PrereqMissing
from clitwy.runtimes import apps, chrome, hints, node, uv


def executable(path: Path, script: str = "exit 0") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{script}\n")
    path.chmod(0o755)
    return path


@pytest.fixture
def binaries(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize(
    "version,opencli,navidm",
    [
        ("v20.18.0", False, False),
        ("v20.18.1", True, False),
        ("v22.0.0", True, True),
        ("v22.0.0-rc.1", False, False),
        ("unknown", False, False),
    ],
)
def test_node_versions(binaries, version, opencli, navidm):
    executable(binaries / "node", f"echo {version}")
    executable(binaries / "npm", 'if [ "$*" = "prefix -g" ]; then echo "/a b"; else echo 10.1.0; fi')
    executable(binaries / "npx", "echo 10.1.0")
    report = node.detect("opencli")
    assert report.available is opencli
    assert report.details == {"node": version, "npm": "10.1.0", "npx": "10.1.0", "prefix": "/a b"}
    assert node.detect("navidm").available is navidm


def test_opencli_when_npx_shadowed_then_npm_is_sufficient(binaries):
    executable(binaries / "node", "echo v22.0.0")
    executable(binaries / "npm", "echo 11.20.0")
    executable(binaries / "npx", "exit 1")
    assert node.require("opencli").available
    with pytest.raises(PrereqMissing, match="npx"):
        node.require("navidm")


def test_missing_and_failed_probes(binaries):
    executable(binaries / "node", "exit 1")
    assert {r.name for r in node.detect("opencli").missing} == {"node", "npm"}
    with pytest.raises(PrereqMissing):
        node.require("navidm")
    assert uv.detect() is None
    with pytest.raises(PrereqMissing):
        uv.install("demo")


@pytest.mark.parametrize(
    "system,browser,path",
    [
        ("Darwin", "chrome", "Google Chrome.app/Contents/MacOS/Google Chrome"),
        ("Darwin", "arc", "Arc.app/Contents/MacOS/Arc"),
        ("Windows", "edge", "Microsoft/Edge/Application/msedge.exe"),
        ("Windows", "brave", "BraveSoftware/Brave-Browser/Application/brave.exe"),
        ("Windows", "arc", "Microsoft/WindowsApps/Arc.exe"),
        ("Linux", "chrome", "google-chrome-stable"),
        ("Linux", "brave", "brave-browser"),
        ("Linux", "edge", "microsoft-edge"),
    ],
)
def test_browser_locations(binaries, monkeypatch, system, browser, path):
    monkeypatch.setattr(chrome.platform, "system", lambda: system)
    monkeypatch.setattr(chrome, "MAC_ROOTS", (binaries,))
    monkeypatch.setenv("LOCALAPPDATA", str(binaries))
    target = executable(binaries / path)
    assert chrome.detect()[browser] == str(target)


@pytest.mark.parametrize(
    "system,manager,command",
    [
        ("Darwin", "brew", "brew install node"),
        ("Windows", "winget", "winget install --id OpenJS.NodeJS.LTS --exact"),
        ("Windows", "scoop", "scoop install nodejs-lts"),
        ("Linux", "apt", "sudo apt install nodejs npm"),
        ("Linux", "dnf", "sudo dnf install nodejs npm"),
    ],
)
def test_hint_requires_consent(binaries, monkeypatch, capsys, system, manager, command):
    monkeypatch.setattr(hints.platform, "system", lambda: system)
    executable(binaries / manager, 'echo "$*" > "$0.called"')
    executable(binaries / "sudo", '[ "$1" = "-n" ] || exit 1; shift; exec "$@"')
    called = binaries / f"{manager}.called"
    hints.install("node")
    assert capsys.readouterr().out.strip() == command
    assert not called.exists()
    hints.install("node", yes=True)
    if system == "Linux":
        command = f"sudo -n {manager} install -y nodejs npm"
    assert capsys.readouterr().out.strip() == command
    assert called.read_text().strip() == command.split(manager + " ")[1]


def test_app_map_covers_pinned_harnesses():
    # Directories containing agent-harness at CLI-Anything 34f5195.
    pinned = """
    3mf adguardhome anygen audacity blender browser calibre cc-switch chromadb cloudanalyzer cloudcompare
    comfyui dify-workflow drawio eez-studio eth2-quickstart exa firefly-iii freecad gimp godot inkscape
    intelwatch iterm2 joplin jumpserver kdenlive krita libreoffice live2d lldb macrocli mailchimp mermaid
    minimax mubu musescore n8n notebooklm novita nsight-graphics nslogger obs-studio obsidian ollama
    openrefine openscreen pm2 qgis quietshrink rekordbox renderdoc rms safari sbox seaclip shotcut siyuan
    sketch slay_the_spire_ii tigris unimol_tools unrealinsights videocaptioner wavetone web-yu-pri wiremock
    zoom zotero
    """
    harnesses = pinned.split()
    assert len(harnesses) == 69
    assert set(harnesses) <= apps.APPS.keys()


def test_app_detection(binaries, monkeypatch):
    assert apps.detect("anygen").installed is None
    assert not apps.detect("audacity").installed
    path = executable(binaries / "sox", '[ "$1" = "--version" ] && echo "sox 14.4"')
    assert apps.detect("audacity") == apps.AppStatus(True, str(path), "sox 14.4")
    executable(binaries / "melt", '[ "$1" = "-version" ] && echo "melt 7" >&2')
    assert apps.detect("shotcut").version == "melt 7"
    monkeypatch.setenv("KRITA_PATH", str(executable(binaries / "Custom Krita", "exit 1")))
    assert apps.detect("krita") == apps.AppStatus(True, str(binaries / "Custom Krita"), None)


def test_safari_uses_npx_without_global_server(binaries):
    assert not apps.detect("safari").installed
    path = executable(binaries / "npx", '[ "$1" = "--version" ] && echo 11.0.0')
    assert apps.detect("safari") == apps.AppStatus(True, str(path), "11.0.0")


def test_uv_argv_and_listing(binaries):
    executable(
        binaries / "uv",
        """case "$*" in
    --version) echo 'uv 1.0' ;;
    'tool list --json') echo '[{"name":"demo","version":"1"}]' ;;
    *) printf '%s\\n' "$@" ;;
    esac""",
    )
    assert uv.detect() == "uv 1.0"
    assert uv.list_tools() == {"demo": "1"}
    for action in (uv.install, uv.upgrade, uv.uninstall):
        assert action("demo").stdout.splitlines() == ["tool", action.__name__, "demo"]
        with pytest.raises(ValueError):
            action("--all")
    assert uv.install("/a b/pkg").stdout.splitlines()[-1] == "/a b/pkg"
    executable(binaries / "uv", "exit 1")
    with pytest.raises(ClitwyError):
        uv.list_tools()


def test_uv_invalid_list(binaries):
    executable(binaries / "uv", "echo '[{}]'")
    with pytest.raises(ClitwyError):
        uv.list_tools()


@pytest.mark.slow
def test_uv_real_local_wheel(tmp_path, monkeypatch):
    for name in ("UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "UV_CACHE_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.setenv("UV_OFFLINE", "1")
    wheel = tmp_path / "twprobe-1.0-py3-none-any.whl"
    info = "twprobe-1.0.dist-info"
    with ZipFile(wheel, "w") as archive:
        archive.writestr("twprobe.py", "def main(): print('ok')\n")
        archive.writestr(f"{info}/METADATA", "Metadata-Version: 2.1\nName: twprobe\nVersion: 1.0\n")
        archive.writestr(f"{info}/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        archive.writestr(f"{info}/entry_points.txt", "[console_scripts]\ntwprobe = twprobe:main\n")
        archive.writestr(f"{info}/RECORD", "".join(f"{n},,\n" for n in [*archive.namelist(), f"{info}/RECORD"]))
    assert uv.detect()
    uv.install(str(wheel))
    assert uv.list_tools() == {"twprobe": "1.0"}
    assert uv.procs.run([str(tmp_path / "UV_TOOL_BIN_DIR" / "twprobe")]).stdout.strip() == "ok"
    uv.upgrade("twprobe")
    uv.uninstall("twprobe")
    assert uv.list_tools() == {}
