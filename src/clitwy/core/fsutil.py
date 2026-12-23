# this_file: src/clitwy/core/fsutil.py
"""Atomic publication and private files for local state."""

import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path


def private_dir(path: Path) -> Path:
    """Create or tighten a dedicated state directory."""
    if path.is_symlink():
        raise ValueError(f"private directory is a symlink: {path}")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        path.chmod(0o700)
    return path


def atomic(path: Path, data: bytes | str, mode: int = 0o600) -> None:
    """Stage in the destination directory and close before replacing on Windows."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data.encode() if isinstance(data, str) else data)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def link_target(path: Path) -> str:
    """Windows reports an absolute link target with an extended-length prefix."""
    return os.readlink(path).removeprefix("\\\\?\\")


def backup(path: Path) -> Path:
    """Save a private, timestamped sibling before updating a configuration."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    target = path.with_name(f"{path.name}.{stamp}.bak")
    atomic(target, path.read_bytes())
    return target
