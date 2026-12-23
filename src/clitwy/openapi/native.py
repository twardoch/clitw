# this_file: src/clitwy/openapi/native.py
"""Entrypoint for package-managed native OpenAPI wrapper files."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

from clitwy.backends import mcp2cli_adapter as adapter
from clitwy.core import procs
from clitwy.credentials import available_keys, reviewed_openapi
from clitwy.paths import home, legacy_openapi, uninstalled_names

from .state import HEADER, NO_BASE, header_args, receipt_hash, registry, scoped_environment, valid_url


def blocked(arg: str) -> bool:
    option = arg.partition("=")[0]
    sources = ("--spec", "--base-url", "--mcp", "--mcp-stdio", "--graphql", "--graphql-endpoint")
    return (
        arg.startswith("@")
        or option.startswith("--mcp")
        or (option.startswith("--") and len(option) > 2 and any(s.startswith(option) for s in sources))
    )


def execute(name: str, argv: list[str]) -> int:
    try:
        # A standalone 2.x script sets only CLITW_HOME before importing execute.
        pinned = os.getenv("CLITW_HOME")
        if pinned and os.getenv("CLITWY_HOME") not in (None, pinned):
            launcher = Path(sys.argv[0])
            if launcher.is_file() and launcher.stat().st_size <= 16384 and legacy_openapi(launcher.read_bytes()):
                os.environ["CLITWY_HOME"] = pinned
        if name in uninstalled_names():
            raise ValueError("provider was uninstalled")
        entry = registry()[name]
        if (expected := os.getenv("CLITWY_OPENAPI_RECEIPT")) and expected != receipt_hash(entry):
            raise ValueError("OpenAPI binding changed before launch")
        from clitwy.migrate.upgrade import RETIRED, former_default, intact

        if name in RETIRED and former_default(name, entry) and intact(name, entry):
            raise ValueError("this bundled integration was retired; configure a new --spec to use a custom service")
        snapshot = Path(entry["source"])
        if (
            snapshot.parent != home() / "openapi" / name
            or snapshot.is_symlink()
            or (hashlib.sha256(snapshot.read_bytes()).hexdigest() + ".json" != snapshot.name)
        ):
            raise ValueError("OpenAPI snapshot failed content verification; reinstall the wrapper")
        base = entry["base_url"]
        if base and not valid_url(base, base=True):
            raise ValueError("invalid configured API base")
        globals_, operation = adapter.split_args(argv)
        if any(blocked(arg) for arg in globals_) or (operation and operation[0].startswith("@")):
            raise ValueError("a named wrapper only accepts its configured API source and destination")
        if not base and not ({"-h", "--help", "--list", "--version"} & set(argv)):
            raise ValueError("configure this wrapper's API origin with clitwy openapi install NAME --base-url URL")
        env = scoped_environment()
        auth = entry.get("auth", "")
        if not os.getenv("CLITW_OPENAPI_ANONYMOUS"):
            values = available_keys() if auth and reviewed_openapi(name, entry) else os.environ
            for template in auth.split(","):
                match = HEADER.fullmatch(template)
                if match:
                    for key in (match[3], match[4]):
                        if key and key in values:
                            env[key] = values[key]
        if policy := os.environ.get("CLITW_OPENAPI_TRACE"):
            env["CLITW_OPENAPI_TRACE"] = policy
        native = [
            sys.executable,
            "-m",
            "clitwy.openapi.native",
            "--spec",
            str(snapshot),
            "--base-url",
            base or NO_BASE,
            *header_args(auth, env),
            *argv,
        ]
        procs.replace(native, env)
    except (KeyError, OSError, ValueError) as exc:
        print(f"{name}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    if sys.argv[1:2] == ["--wrapper"]:
        raise SystemExit(execute(sys.argv[2], sys.argv[3:]))
    if os.getenv("CLITW_OPENAPI_TRACE"):
        from .trace import observe

        observe(json.loads(os.environ["CLITW_OPENAPI_TRACE"]))
    provider = Path(sys.argv[2]).parent.name if len(sys.argv) > 2 and sys.argv[1] == "--spec" else ""
    raise SystemExit(adapter.native_main(provider))
