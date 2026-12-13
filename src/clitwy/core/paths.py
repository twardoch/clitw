# this_file: src/clitwy/core/paths.py
"""Resolve 3.x state while retaining existing 2.x installations in place."""

import os
import sysconfig
from hashlib import sha256
from pathlib import Path, PurePath

from platformdirs import user_data_path


def state_path[P: PurePath](base: P, legacy_exists: bool, current: P | None, legacy: P | None) -> P:
    return current or legacy or base / ("clitw" if legacy_exists else "clitwy")


def home() -> Path:
    base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share").expanduser()
    current, legacy = os.getenv("CLITWY_HOME"), os.getenv("CLITW_HOME")
    return (
        state_path(
            base, (base / "clitw").is_dir(), Path(current) if current else None, Path(legacy) if legacy else None
        )
        .expanduser()
        .resolve()
    )


def bin_dir() -> Path:
    return home() / "bin"


def default_bin() -> Path:
    if directory := os.getenv("XDG_BIN_HOME") or os.getenv("UV_TOOL_BIN_DIR"):
        return Path(directory)
    if os.name == "nt":
        return Path(sysconfig.get_path("scripts", scheme="nt_user"))
    return Path.home() / ".local/bin"


def registry_dir() -> Path:
    return home() / "registry"


def profile_dir(provider_id: str, name: str) -> Path:
    """Hash free text to avoid traversal, reserved device names and case folding."""
    return home() / "profiles" / sha256(provider_id.encode()).hexdigest() / sha256(name.encode()).hexdigest()


def user_overlay(filename: str) -> Path:
    """Read the legacy overlay only when its replacement is absent."""
    current = user_data_path("com.twardoch.clitwy", appauthor=False) / "data" / filename
    legacy = user_data_path("com.twardoch.clitw", appauthor=False) / "data" / filename
    return legacy if not current.exists() and legacy.exists() else current
