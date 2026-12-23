# this_file: tests/fakes.py
"""Fake command-line tools written in shell, for runtime and connector tests."""

import os
import shutil
from pathlib import Path

# Git for Windows supplies sh. Find it before a test replaces PATH.
SH = shutil.which("sh")


def executable(path: Path, script: str = "exit 0") -> Path:
    """Write a shell script and return the path that starts it, a .cmd launcher on Windows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{script}\n", newline="\n")
    path.chmod(0o755)
    if os.name != "nt" or path.suffix == ".exe":
        return path
    assert SH, "Install Git for Windows to run the shell fixtures"
    path.with_name(path.name + ".cmd").write_text(f'@"{SH}" "%~dpn0" %*\n')
    return Path(shutil.which(path))
