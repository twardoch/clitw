# this_file: src/clitwy/secrets/envfiles.py
"""Explicit dotenv I/O. Never expand process variables into persisted values."""

from pathlib import Path

from dotenv import dotenv_values
from pydantic import TypeAdapter

from clitwy.core.fsutil import atomic
from clitwy.core.models import EnvName

ENV = TypeAdapter(dict[EnvName, str])


def read_env(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8") as stream:
        values = dotenv_values(stream=stream, interpolate=False)
    return ENV.validate_python({k: v for k, v in values.items() if v is not None})


def export_env(path: Path, values: dict[str, str]) -> None:
    if path.is_symlink():
        raise ValueError("Refusing to export to a symlink")
    lines = []
    for key, value in ENV.validate_python(values).items():
        escaped = value.replace("\\", "\\\\").replace("'", "\\'")
        lines.append(f"{key}='{escaped}'\n" if value else f"{key}=\n")
    atomic(path, "".join(lines))


def masked(values: dict) -> dict[str, str]:
    return dict.fromkeys(values, "****")
