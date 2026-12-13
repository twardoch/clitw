# this_file: scripts/importers/opencli.py
"""Read only pinned Git objects. Run with the path to the OpenCLI checkout."""

import json
import subprocess
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

from clitwy.core.models import Provider

CATALOG = Path(__file__).resolve().parents[2] / "src/clitwy/catalog"
REPO = "https://github.com/jackwener/opencli"


def generate(checkout: Path, destination: Path) -> None:
    pin = tomllib.loads((CATALOG / "pins.toml").read_text())["opencli"]
    commit = pin["source_commit"]
    git = ["git", "-C", str(checkout), "show"]
    manifest = json.loads(subprocess.check_output([*git, f"{commit}:cli-manifest.json"]))
    timestamp = subprocess.check_output([*git, "-s", "--format=%cI", commit], text=True).strip()
    source = {
        "origin": f"{REPO}/blob/{commit}/cli-manifest.json",
        "commit": commit,
        "version": pin["version"],
        "generated_at": timestamp,
    }
    sites = defaultdict(list)
    for row in manifest:
        if row["access"] not in {"read", "write"}:
            raise ValueError("Unknown OpenCLI access")
        keys = ("name", "description", "access", "strategy", "browser", "args")
        sites[row["site"]].append({k: row[k] for k in keys} | {"columns": row.get("columns", [])})
    providers = []
    for site, commands in sorted(sites.items()):
        access = {c["access"] for c in commands}
        requires = [{"kind": "runtime", "name": "node", "version": ">=20.18.1"}]
        browser = any(c["browser"] for c in commands)
        if browser:
            requires.append({"kind": "app", "name": "Chromium with OpenCLI extension"})
        provider = Provider(
            id=f"opencli:{site}",
            name=f"opencli-{site}",
            backend="opencli",
            kind={"cli"},
            description=f"OpenCLI {site} commands: " + ", ".join(c["name"] for c in commands),
            docs=f"{REPO}/tree/{commit}/clis/{site}",
            source=source,
            license="Apache-2.0",
            requires=requires,
            auth=[{"kind": "browser_session" if browser else "none"}],
            install={"backend": "opencli", "site": site, "commands": commands},
            access=access.pop() if len(access) == 1 else "mixed",
            skills=[{"kind": "generated"}, {"kind": "command", "value": "opencli skills read opencli-browser -f json"}],
        )
        providers.append(provider.model_dump(mode="json", exclude_unset=True))
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(json.dumps(providers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate(Path(sys.argv[1]), CATALOG / "sources/opencli.json")
