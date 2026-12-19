# this_file: scripts/convert_catalog.py
"""Run uv run python scripts/convert_catalog.py [destination] to rebuild the curated catalogs."""

import argparse
import json
import re
from pathlib import Path

import yaml

from clitwy.core.models import Provider
from clitwy.mcp.config import auth_variables
from clitwy.openapi._catalog import auth_kind
from clitwy.service_info import PRICING

ROOT = Path(__file__).resolve().parents[1] / "src/clitwy"
# Pinned revision of the four legacy inputs, also used as their snapshot timestamp.
SOURCE = {"commit": "4a09c6f8371b34c002eeedbbc129343deb54c9ec", "generated_at": "2026-12-13T15:44:55Z"}

FIZEN_SOURCE = {"version": "2026-12-18", "generated_at": "2026-12-18T14:37:00Z"}


def authentication(backend: str, row: dict) -> list[dict]:
    if backend == "mcp":
        variables = auth_variables(row)
        oauth = row["auth_mode"] == "oauth"
    else:
        variables = set(re.findall(r"env:([A-Z_][A-Z0-9_]*)", row["auth"]))
        oauth = auth_kind(row["auth"]) == "o"
    if oauth:
        return [{"kind": "oauth", "flow": "mcp2cli"}]
    return [{"kind": "api_key", "env": env} for env in sorted(variables)] or [{"kind": "none"}]


def convert(backend: str, name: str, row: dict) -> dict:
    install = dict(row, backend=backend)
    aliases = install.pop("legacy")
    if backend == "openapi":
        install["spec"] = install.pop("source")
    enabled = backend == "mcp" or bool(row["base"])
    source = FIZEN_SOURCE if name in {"mcx-fizen-mcpo", "mcx-fizen-apik"} else SOURCE
    if name == "mcx-fizen-company-apik":
        source = {"version": "2026-12-18", "generated_at": "2026-12-18T17:27:02Z"}
    provider = Provider(
        id=f"{backend}:{name[4:].rsplit('-', 1)[0]}",
        name=name,
        backend=backend,
        kind={"cli", "mcp"} if backend == "mcp" else {"cli"},
        description=install.pop("description"),
        docs=install.pop("docs", None),
        source=dict(source, origin=f"{backend}/catalog.json"),
        auth=authentication(backend, row),
        install=install,
        launchers=[name] if enabled else [],
        legacy_names=aliases if isinstance(aliases, list) else [aliases],
    )
    return provider.model_dump(mode="json", exclude_unset=True, exclude_none=True) | {"kind": sorted(provider.kind)}


def legacy(provider: Provider, description: str) -> dict:
    """Restore the 2.x preset with its original, pre-metadata description."""
    row = provider.install.model_dump(exclude_unset=True, exclude={"backend"})
    if provider.backend == "mcp":
        return dict(row, legacy=provider.legacy_names[0], description=description, docs=provider.docs)
    return dict(row, source=row.pop("spec"), description=description, legacy=provider.legacy_names)


def write_json(path: Path, data: list | dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and json.loads(path.read_bytes()) == data:
        return  # Keep the existing layout of the 2.x presets.
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def generate(destination: Path) -> None:
    folder = destination / "catalog"
    metadata = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
    health = json.loads((ROOT / "catalog/health.json").read_bytes())
    prices = {n: {k: v for k, v in row.items() if k in PRICING} for n, row in metadata.items()}
    merged = []
    for backend in ("mcp", "openapi"):
        presets = json.loads((ROOT / backend / "catalog.json").read_bytes())
        records = [convert(backend, name, row) for name, row in presets.items()]
        write_json(folder / "sources" / f"{backend}.json", records)
        for record in records:
            name = record["name"]
            fields = metadata[name]
            record.update(description=fields.get("info", record["description"]), tags=fields["tags"])
            if "url" in fields:
                record["homepage"] = fields["url"]
            if prices[name]:
                record["pricing"] = prices[name]
            if name in health:
                record["health"] = health[name]
            merged.append(record)
    for backend in ("graphql", "opencli", "navidm", "clianything"):
        source = Path("sources") / f"{backend}.json"
        rows = json.loads((ROOT / "catalog" / source).read_bytes())
        if not rows or any(Provider.model_validate(row).backend != backend for row in rows):
            raise ValueError(f"Invalid source catalog: {backend}")
        write_json(folder / source, rows)
        merged.extend(rows)
    for field in ("id", "name"):
        if len({row[field] for row in merged}) != len(merged):
            raise ValueError(f"Duplicate provider {field}")
    write_json(folder / "health.json", health)
    (folder / "pricing.yaml").write_text(
        yaml.safe_dump({k: v for k, v in prices.items() if v}, allow_unicode=True), encoding="utf-8"
    )
    write_json(folder / "providers.json", merged)


def export_legacy(destination: Path) -> None:
    """Rebuild 2.x catalogs even when the original legacy files are absent."""
    folder = destination / "catalog"
    providers = [Provider.model_validate(row) for row in json.loads((folder / "providers.json").read_bytes())]
    for backend in ("mcp", "openapi"):
        source = json.loads((folder / "sources" / f"{backend}.json").read_bytes())
        descriptions = {entry["id"]: entry["description"] for entry in source}
        rows = {p.name: legacy(p, descriptions[p.id]) for p in providers if p.backend == backend}
        write_json(destination / backend / "catalog.json", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--legacy-only", action="store_true", help="read the merged snapshot without reconverting")
    args = parser.parse_args()
    if not args.legacy_only:
        generate(args.destination)
    export_legacy(args.destination)
