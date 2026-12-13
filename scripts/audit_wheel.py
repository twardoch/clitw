# this_file: scripts/audit_wheel.py
"""Audit the release wheel without importing the project or accessing vendor/."""

import json
import sys
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

STATIC = "clitwy/gui/static/"
LICENSES = {"htmx-2.0.11": b"Zero-Clause BSD", "alpine-csp-3.17.6": b"MIT License"}
SOURCES = ("mcp", "openapi", "graphql", "opencli", "navidm", "clianything")


def audit(wheel: Path) -> None:
    with ZipFile(wheel) as archive:
        for name in archive.namelist():
            path = PurePosixPath(name)
            if path.parts[0] != "clitwy" and not path.parts[0].endswith((".dist-info", ".data")):
                raise SystemExit(f"foreign package: {name}")
            if {"vendor", "node_modules", ".git", "_private", ".."}.intersection(path.parts):
                raise SystemExit(f"foreign path: {name}")
            if (
                name.endswith(".js")
                and name != STATIC + "app.js"
                and name not in {STATIC + asset + ".min.js" for asset in LICENSES}
            ):
                raise SystemExit(f"foreign script: {name}")
        for asset, license_name in LICENSES.items():
            if not archive.read(STATIC + asset + ".min.js") or license_name not in archive.read(
                STATIC + asset + ".LICENSE"
            ):
                raise SystemExit(f"invalid asset or license: {asset}")

        sources = {}
        for backend in SOURCES:
            records = json.loads(archive.read(f"clitwy/catalog/sources/{backend}.json"))
            if not records:
                raise SystemExit(f"empty catalog: {backend}")
            for record in records:
                source = record["source"]
                if not (
                    source["origin"] and source["generated_at"] and (source.get("commit") or source.get("version"))
                ):
                    raise SystemExit(f"missing provenance: {record['id']}")
                if record["id"] in sources:
                    raise SystemExit(f"duplicate provider: {record['id']}")
                sources[record["id"]] = source
        providers = json.loads(archive.read("clitwy/catalog/providers.json"))
        if len(providers) != len(sources) or {row["id"]: row["source"] for row in providers} != sources:
            raise SystemExit("merged catalog does not match source provenance")
        print(f"{wheel.name}: {len(sources)} providers and {len(LICENSES)} licensed assets verified")


if __name__ == "__main__":
    try:
        audit(Path(sys.argv[1]))
    except KeyError as exc:
        raise SystemExit(f"missing wheel entry or field: {exc}") from exc
