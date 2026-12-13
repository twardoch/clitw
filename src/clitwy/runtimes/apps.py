# this_file: src/clitwy/runtimes/apps.py
"""Primary backing executables from CLI-Anything 34f5195 (see catalog/pins.toml)."""

import os
import shutil
from dataclasses import dataclass
from glob import glob
from pathlib import Path

from . import probe


@dataclass(frozen=True)
class App:
    binaries: str
    version_flag: str | None = "--version"
    hints: tuple[str, ...] = ()
    override: str | None = None


@dataclass(frozen=True)
class AppStatus:
    """None means no fixed local executable, e.g. an HTTP service."""

    installed: bool | None
    path: str | None = None
    version: str | None = None


# Don't launch GUI applications that lack a known noninteractive version command.
APPS: dict[str, App | None] = {
    "audacity": App("sox"),
    "blender": App("blender", hints=("/Applications/Blender.app/Contents/MacOS/Blender",)),
    "browser": App("npx"),
    "calibre": App("calibredb", hints=("/Applications/calibre.app/Contents/MacOS/calibredb",)),
    "cc-switch": App("cc-switch", None, ("/Applications/CC Switch.app/Contents/MacOS/cc-switch",)),
    "cloudcompare": App("CloudCompare cloudcompare", None, ("/snap/bin/cloudcompare",)),
    "dify-workflow": App("dify-workflow"),
    "drawio": App("draw.io drawio draw.io.exe", None, ("/Applications/draw.io.app/Contents/MacOS/draw.io",)),
    "eez-studio": App("node", override="EEZ_STUDIO_NODE"),
    "eth2-quickstart": App("eth2qs.sh", None),
    "freecad": App(
        "freecadcmd FreeCADCmd freecad FreeCAD",
        hints=(
            "/Applications/FreeCAD.app/Contents/MacOS/FreeCADCmd",
            "/Applications/FreeCAD.app/Contents/MacOS/FreeCAD",
            "C:/Program Files*/FreeCAD*/bin/FreeCADCmd.exe",
            "C:/Program Files*/FreeCAD*/bin/FreeCAD.exe",
            "/snap/bin/freecad",
        ),
        override="FREECAD_PATH",
    ),
    "gimp": App("gimp gimp-3.0 gimp-2.10 gimp-2.99", hints=("/Applications/GIMP.app/Contents/MacOS/gimp*",)),
    "godot": App("godot godot4 Godot", override="GODOT_BIN"),
    "inkscape": App("inkscape", hints=("/Applications/Inkscape.app/Contents/MacOS/inkscape",)),
    "intelwatch": App("node"),
    "iterm2": App(
        "iTerm2",
        None,
        ("/Applications/iTerm.app/Contents/MacOS/iTerm2", "~/Applications/iTerm.app/Contents/MacOS/iTerm2"),
    ),
    "joplin": App("joplin", "version"),
    "kdenlive": App("melt", "-version"),
    "krita": App(
        "krita",
        hints=("/Applications/krita.app/Contents/MacOS/krita", "C:/Program Files*/Krita*/bin/krita*.exe"),
        override="KRITA_PATH",
    ),
    "libreoffice": App(
        "libreoffice soffice",
        hints=(
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            "C:/Program Files*/LibreOffice/program/soffice.exe",
        ),
    ),
    "lldb": App("lldb"),
    "mubu": App("Mubu mubu", None, ("/Applications/Mubu.app/Contents/MacOS/Mubu",)),
    "musescore": App(
        "mscore mscore4 MuseScore4",
        hints=(
            "/Applications/MuseScore 4.app/Contents/MacOS/mscore",
            "~/Applications/MuseScore 4.app/Contents/MacOS/mscore",
            "C:/Program Files*/MuseScore 4/bin/MuseScore4.exe",
            "/snap/musescore/current/bin/mscore4",
        ),
        override="MUSESCORE_PATH",
    ),
    "n8n": App("n8n"),
    "notebooklm": App("notebooklm"),
    "nsight-graphics": App("ngfx.exe ngfx"),
    "obs-studio": App("obs obs64", hints=("/Applications/OBS.app/Contents/MacOS/OBS",)),
    "obsidian": App("obsidian", None, ("/Applications/Obsidian.app/Contents/MacOS/Obsidian",)),
    "ollama": App("ollama"),
    "openrefine": App("openrefine refine OpenRefine", None),
    "openscreen": App("ffmpeg", "-version"),
    "pm2": App("pm2", None),
    "qgis": App("qgis_process"),
    "quietshrink": App("quietshrink", None),
    "rekordbox": App("rekordbox", None, ("/Applications/rekordbox*/rekordbox.app/Contents/MacOS/rekordbox",)),
    "renderdoc": App("renderdoccmd"),
    "safari": App("safari-mcp", None),
    "sbox": App("sbox-dev.exe sbox-dev", None, ("$SBOX_PATH/sbox-dev.exe",)),
    "shotcut": App("melt", "-version"),
    "sketch": App("node"),
    "slay_the_spire_ii": App("SlayTheSpire2", None),
    "tigris": App("tigris", "version"),
    "unrealinsights": App(
        "UnrealInsights.exe", None, ("C:/Program Files/Epic Games/UE_*/Engine/Binaries/Win64/UnrealInsights.exe",)
    ),
    "videocaptioner": App("videocaptioner"),
    "wavetone": App("wavetone.exe", None, ("$WAVETONE_HOME/wavetone.exe",), "WAVETONE_EXE"),
    "zotero": App(
        "zotero zotero.exe",
        None,
        (
            "/Applications/Zotero.app/Contents/MacOS/zotero",
            "C:/Program Files*/Zotero/zotero.exe",
            "/usr/lib/zotero/zotero",
        ),
        "ZOTERO_EXECUTABLE",
    ),
}
APPS.update(
    dict.fromkeys(
        [
            "3mf",
            "adguardhome",
            "anygen",
            "chromadb",
            "cloudanalyzer",
            "comfyui",
            "exa",
            "firefly-iii",
            "jumpserver",
            "live2d",
            "macrocli",
            "mailchimp",
            "mermaid",
            "minimax",
            "novita",
            "nslogger",
            "rms",
            "seaclip",
            "siyuan",
            "unimol_tools",
            "web-yu-pri",
            "wiremock",
            "zoom",
        ]
    )
)


def detect(name: str) -> AppStatus:
    app = APPS[name.lower()]
    if app is None:
        return AppStatus(None)
    candidates = app.binaries.split()
    if app.override and (override := os.environ.get(app.override)):
        candidates.insert(0, override)
    for hint in app.hints:
        path_hint = os.path.expandvars(os.path.expanduser(hint))
        if Path(path_hint).is_absolute():
            candidates.extend(glob(path_hint))
    for binary in candidates:
        if path := shutil.which(binary):
            version = probe(path, app.version_flag) if app.version_flag else None
            return AppStatus(True, path, version)
    return AppStatus(False)
