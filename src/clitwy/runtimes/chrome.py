# this_file: src/clitwy/runtimes/chrome.py
"""Locate Chromium-family browsers without starting a browser session."""

import os
import platform
import shutil
from pathlib import Path

MAC_ROOTS = (Path("/Applications"), Path.home() / "Applications")
MAC = {"chrome": "Google Chrome", "arc": "Arc", "edge": "Microsoft Edge", "brave": "Brave Browser"}
WINDOWS = {
    "chrome": "Google/Chrome/Application/chrome.exe",
    "edge": "Microsoft/Edge/Application/msedge.exe",
    "brave": "BraveSoftware/Brave-Browser/Application/brave.exe",
    "arc": "Microsoft/WindowsApps/Arc.exe",
}
LINUX = {
    "chrome": ("google-chrome", "google-chrome-stable"),
    "edge": ("microsoft-edge", "microsoft-edge-stable"),
    "brave": ("brave-browser", "brave-browser-stable", "brave"),
}


def detect() -> dict[str, str]:
    match platform.system():
        case "Darwin":
            paths = {
                key: [root / f"{name}.app/Contents/MacOS/{name}" for root in MAC_ROOTS] for key, name in MAC.items()
            }
        case "Windows":
            roots = [
                Path(os.environ[key])
                for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
                if os.environ.get(key)
            ]
            paths = {key: [*(root / name for root in roots), Path(name).name] for key, name in WINDOWS.items()}
        case "Linux":
            paths = LINUX
        case _:
            return {}
    found = {}
    for key, names in paths.items():
        for name in names:
            if path := shutil.which(str(name)):
                found[key] = path
                break
    return found
