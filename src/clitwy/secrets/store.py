# this_file: src/clitwy/secrets/store.py
"""Secret storage boundary shared by keyring and file implementations."""

import json
import os
import stat
import warnings
from functools import cache
from pathlib import Path
from typing import Protocol

import keyring

from clitwy.core.fsutil import atomic
from clitwy.core.models import SecretRef
from clitwy.core.paths import home
from clitwy.core.registry import install_lock


class SecretStore(Protocol):
    def get(self, ref: SecretRef) -> str | None: ...
    def set(self, ref: SecretRef, value: str) -> None: ...
    def delete(self, ref: SecretRef) -> None: ...
    def list(self, prefix: str) -> list[SecretRef]: ...


def private_json(path: Path) -> object:
    """Open and check the same descriptor before decoding private data."""
    if path.is_symlink():
        raise ValueError("The clitwy credentials file must be a regular private file.")
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), encoding="utf-8") as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or (
                os.name == "posix" and (info.st_mode & 0o077 or info.st_uid != os.getuid())
            ):
                raise ValueError("The clitwy credentials file must be private (chmod 600).")
            values = json.load(f)
    except FileNotFoundError:
        return {}
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("Invalid clitwy credentials file.") from None
    return values


def _validate(value: str) -> None:
    if not value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("The credential must be a nonempty single-line value.")


class FileStore:
    """Private, atomic JSON storage. Legacy keys remain in their own file."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or home() / "secrets.json"

    def read(self) -> dict[str, str]:
        values = private_json(self.path)
        if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
            raise ValueError("Invalid clitwy credentials file.")
        return values

    def update(self, name: str, value: str | None) -> None:
        with install_lock():
            values = self.read()
            if value is None:
                values.pop(name, None)
            else:
                _validate(value)
                values[name] = value
            atomic(self.path, json.dumps(values) + "\n")

    def get(self, ref: SecretRef) -> str | None:
        return self.read().get(ref.path)

    def set(self, ref: SecretRef, value: str) -> None:
        self.update(ref.path, value)

    def delete(self, ref: SecretRef) -> None:
        self.update(ref.path, None)

    def list(self, prefix: str = "") -> list[SecretRef]:
        return [SecretRef(path=k) for k in sorted(self.read()) if k.startswith(prefix)]


@cache
def _warn_fallback() -> None:
    warnings.warn("No keyring backend available. Using the private file store.", RuntimeWarning, stacklevel=3)


class KeyringStore:
    """Store values in the OS keyring and index only their names locally."""

    def __init__(self) -> None:
        self.backend = keyring.get_keyring()
        self.service = f"clitwy:{home()}"
        self.fallback = self.backend.priority <= 0
        if self.fallback:
            _warn_fallback()
            self.files = FileStore()
        else:
            self.files = FileStore(home() / "keyring-index.json")

    def get(self, ref: SecretRef) -> str | None:
        if self.fallback:
            return self.files.get(ref)
        return self.backend.get_password(self.service, ref.path)

    def set(self, ref: SecretRef, value: str) -> None:
        if self.fallback:
            return self.files.set(ref, value)
        _validate(value)
        with install_lock():
            self.backend.set_password(self.service, ref.path, value)
            self.files.set(ref, "indexed")

    def delete(self, ref: SecretRef) -> None:
        with install_lock():
            if not self.fallback and self.get(ref) is not None:
                self.backend.delete_password(self.service, ref.path)
            self.files.delete(ref)

    def list(self, prefix: str = "") -> list[SecretRef]:
        return self.files.list(prefix)
