# this_file: src/clitwy/secrets/envfiles.py
"""Explicit dotenv I/O. Never expand process variables into persisted values."""

from pathlib import Path

from dotenv.parser import parse_stream
from pydantic import TypeAdapter, ValidationError

from clitwy.core.fsutil import atomic
from clitwy.core.models import EnvName

ENV = TypeAdapter(dict[EnvName, str])


def _validated(values: dict[str, str]) -> dict[str, str]:
    try:
        checked = ENV.validate_python(values)
    except ValidationError:
        raise ValueError("Invalid environment entry") from None
    if any("\0" in value for value in checked.values()):
        raise ValueError("Environment values cannot contain NUL")
    return checked


def read_env(path: Path) -> dict[str, str]:
    # dotenv_values logs malformed bindings and returns a partial result.
    values = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for binding in parse_stream(stream):
            if binding.error or "\0" in binding.original.string:
                raise ValueError(f"Invalid dotenv entry at line {binding.original.line}")
            if binding.key is not None and binding.value is not None:
                values[binding.key] = binding.value
    return _validated(values)


def export_env(path: Path, values: dict[str, str]) -> None:
    if path.is_symlink():
        raise ValueError("Refusing to export to a symlink")
    lines = []
    for key, value in _validated(values).items():
        escaped = value.replace("\\", "\\\\").replace("'", "\\'")
        lines.append(f"{key}='{escaped}'\n" if value else f"{key}=\n")
    atomic(path, "".join(lines))


def masked(values: dict) -> dict[str, str]:
    return dict.fromkeys(values, "****")
