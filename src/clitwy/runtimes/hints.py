# this_file: src/clitwy/runtimes/hints.py
"""Show OS-specific install commands. Execution requires explicit consent."""

import platform
import shutil
from typing import Literal

from clitwy.core import procs
from clitwy.core.errors import PrereqMissing
from clitwy.core.models import RunResult


def install(runtime: Literal["node", "uv", "chrome"], *, yes: bool = False) -> RunResult | None:
    match platform.system():
        case "Darwin":
            command = "brew install " + {"node": "node", "uv": "uv", "chrome": "--cask google-chrome"}[runtime]
        case "Windows" if shutil.which("scoop") and not shutil.which("winget"):
            command = "scoop install " + {"node": "nodejs-lts", "uv": "uv", "chrome": "extras/googlechrome"}[runtime]
        case "Windows":
            package = {"node": "OpenJS.NodeJS.LTS", "uv": "astral-sh.uv", "chrome": "Google.Chrome"}[runtime]
            command = f"winget install --id {package} --exact"
        case "Linux":
            manager = "dnf" if shutil.which("dnf") and not shutil.which("apt") else "apt"
            package = {"node": "nodejs npm", "uv": "uv", "chrome": "google-chrome-stable"}[runtime]
            command = f"sudo -n {manager} install -y {package}" if yes else f"sudo {manager} install {package}"
        case _:
            raise PrereqMissing(f"Install {runtime} manually on {platform.system()}")
    print(command, flush=True)
    return procs.run(command.split(), timeout=300) if yes else None
