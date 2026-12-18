# this_file: scripts/importers/vexy.py
"""Regenerate catalog/plugins/vexy.json from the pinned Vexy revision.

Run with the path to a vexy-opencli-plugins checkout whose node_modules holds
@jackwener/opencli. The pinned commit is exported with git archive into a
temporary directory. Node imports every root vexy-*.js there with OpenCLI's own
registry and reports the registered commands. Nothing runs against a site.
"""

import json
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from io import BytesIO
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[2] / "src/clitwy/catalog"
REPO = "https://github.com/vexyart/vexy-opencli-plugins"
DUMP = """
import { readdirSync } from "node:fs";
import { getRegistry } from "@jackwener/opencli/registry";
for (const file of readdirSync(".").filter((n) => /^vexy-.*\\.js$/.test(n)).sort())
  await import(`./${file}`);
const commands = [...getRegistry().values()].map((c) => ({
  site: c.site,
  name: c.name,
  description: c.description ?? "",
  access: c.access,
  strategy: c.strategy ?? "public",
  args: (c.args ?? []).map((a) => ({
    name: a.name,
    type: a.type ?? "str",
    default: a.default ?? null,
    required: Boolean(a.required),
    help: a.help ?? "",
  })),
  columns: c.columns ?? [],
}));
console.log(JSON.stringify(commands));
"""


def generate(checkout: Path, destination: Path) -> None:
    pin = tomllib.loads((CATALOG / "pins.toml").read_text())["opencli-plugins"]["vexy-opencli-plugins"]
    commit = pin["source_commit"]
    git = ["git", "-C", str(checkout)]
    archive = subprocess.check_output([*git, "archive", "--format=tar", commit])
    timestamp = subprocess.check_output([*git, "show", "-s", "--format=%cI", commit], text=True).strip()
    modules = checkout.resolve() / "node_modules"
    if not (modules / "@jackwener/opencli").is_dir():
        raise SystemExit("Install the checkout's dependencies first (bun install).")
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        with tarfile.open(fileobj=BytesIO(archive)) as tar:
            tar.extractall(root, filter="data")
        version = json.loads((root / "package.json").read_text())["version"]
        if version != pin["version"]:
            raise SystemExit(f"pins.toml says {pin['version']}, the commit says {version}")
        (root / "node_modules").symlink_to(modules, target_is_directory=True)
        (root / "dump.mjs").write_text(DUMP)
        output = subprocess.check_output(["node", "dump.mjs"], cwd=root, text=True)
    commands = sorted(json.loads(output), key=lambda row: (row["site"], row["name"]))
    if {row["access"] for row in commands} - {"read", "write"}:
        raise ValueError("Unknown Vexy access")
    inventory = {
        "plugin": "vexy",
        "npm": pin["npm"],
        "version": version,
        "license": "Apache-2.0",
        "source": {"origin": f"{REPO}/tree/{commit}", "commit": commit, "generated_at": timestamp},
        "commands": commands,
    }
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/importers/vexy.py <vexy-opencli-plugins checkout>")
    generate(Path(sys.argv[1]), CATALOG / "plugins/vexy.json")
