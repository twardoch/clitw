# this_file: scripts/importers/clianything.py
"""Read only pinned Git objects. Never evaluate upstream setup files or registry recipes."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from clitwy.core.models import Provider
from clitwy.runtimes.apps import APPS

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "src/clitwy/catalog"
REPO = "https://github.com/HKUDS/CLI-Anything"
KEYS = dict.fromkeys(["anygen", "exa", "macrocli", "mailchimp", "minimax", "n8n", "novita", "obsidian", "tinyfish"])
KEYS.update(
    adguardhome="AGH_PASSWORD",
    browser="DOMSHELL_TOKEN",
    rms="RMS_API_TOKEN",
    siyuan="SIYUAN_TOKEN",
    wiremock="WIREMOCK_PASSWORD",
    zotero="OPENAI_API_KEY",
)
PLATFORM = {
    "quietshrink": "macos",
    "iterm2": "macos",
    "safari": "macos",
    "wavetone": "windows",
    "unrealinsights": "windows",
    "sbox": "windows",
}
CATEGORIES = {"scientific": "science", "gamedev": "game", "knowledge-management": "knowledge", "graphics": "image"}


def manual(reason: str) -> dict:
    return {"kind": "manual", "reason": reason}


def public_install(row: dict) -> dict:
    name = row["name"]
    manager = row.get("package_manager")
    if manager == "npm":
        package = row["npm_package"]
        if not re.fullmatch(r"npm install -g " + re.escape(package), row["install_cmd"]):
            if (
                name == "cloakbrowser"
                and row["install_cmd"] == "npm install -g @dreamor/cloakbrowser-cli cloakbrowser playwright-core"
            ):
                return manual("Requires three separately managed npm packages")
            raise ValueError(f"Unrecognised npm recipe for {name}")
    elif name in {"py4csr", "obsidian-agent-cli"}:
        manager, package = "uv", name
    elif name in {"1password-cli", "deployhq"}:
        manager, package = "brew", "1password-cli" if name == "1password-cli" else "deployhq/tap/dhq"
    else:
        return manual(
            {
                "bundled": "Bundled with the upstream application",
                "go": "Requires Go",
                "script": "Requires a vendor installer",
            }.get(manager, "External Git source outside the pinned repository")
        )
    return {"kind": "package", "manager": manager, "package": package}


def harness(name: str, folder: str, present: bool) -> dict:
    if name in {"zotero", "tinyfish", "inkstitch", "meerk40t"}:
        return {"kind": "package", "manager": "uv", "package": f"cli-anything-{name}"}
    if not present:
        return manual("No harness in the pinned repository, external source only")
    if name == "sketch":
        return manual("Local Node.js project without a published package in the registry")
    return {"kind": "harness", "subdirectory": folder}


def licence(folder: str, blobs: dict, read) -> str:
    for file in ("setup.py", "pyproject.toml"):
        path = f"{folder}/{file}"
        if path not in blobs:
            continue
        text = read("show", blobs[path])
        if "MIT License" in text or 'text = "MIT"' in text:
            return "MIT"
        if "(GPLv3)" in text:
            return "GPL-3.0-only"
    return "Apache-2.0"


def generate(repo: Path, destination: Path, report: Path) -> None:
    pin = tomllib.loads((CATALOG / "pins.toml").read_text())["cli-anything"]["source_commit"]

    def read(*args: str) -> str:
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

    timestamp = read("show", "-s", "--format=%cI", pin)
    blobs = {
        path: meta.split()[-1]
        for line in read("ls-tree", "-r", pin).splitlines()
        for meta, path in [line.split("\t", 1)]
    }
    providers = []
    missing = []
    drift = []
    for file, group in [
        ("registry.json", "harness"),
        ("public_registry.json", "public"),
        ("matrix_registry.json", "matrix"),
    ]:
        registry = json.loads(read("show", f"{pin}:{file}"))
        for row in registry["matrices" if group == "matrix" else "clis"]:
            name = row["name"]
            tags = [group]
            skill = row["skill_md"] or ""
            license_id = "NOASSERTION"
            if group == "matrix":
                spec = {"kind": "bundle", "members": ["cla:" + m for m in row["clis"]]}
                license_id = "Apache-2.0"
            elif group == "public":
                spec = public_install(row)
            else:
                folder = {"3mf": "3MF", "qgis": "QGIS"}.get(name, name) + "/agent-harness"
                present = any(p.startswith(folder + "/") for p in blobs)
                spec = harness(name, folder, present)
                if not present:
                    missing.append(name)
                    tags.append("missing-harness")
                else:
                    license_id = licence(folder, blobs, read)
                    launcher = "cli-anything-threemf" if name == "3mf" else row["entry_point"]
                    canonical = skill if skill.startswith("skills/") else f"skills/{launcher}/SKILL.md"
                    packaged = next(
                        (p for p in blobs if p.startswith(folder + "/cli_anything/") and p.endswith("/SKILL.md")), None
                    )
                    if canonical in blobs:
                        skill = canonical
                    elif packaged:
                        skill = packaged
                    if not packaged or blobs.get(canonical) != blobs[packaged]:
                        drift.append(
                            f"| {name} | {canonical if canonical in blobs else 'missing'} | {packaged or 'missing'} |"
                        )
            requires = []
            if spec["kind"] in {"package", "harness"}:
                requires.append({"kind": "runtime", "name": spec.get("manager", "uv")})
            if group == "harness" and APPS.get(name):
                requires.append({"kind": "app", "name": name})
            if platform := row.get("platform") or PLATFORM.get(name):
                requires.append({"kind": "platform", "name": platform})
            if skill in blobs:
                skill = f"https://raw.githubusercontent.com/HKUDS/CLI-Anything/{pin}/{skill}"
            key = KEYS.get(name) or name.upper() + "_API_KEY"
            provider = Provider(
                id=f"cla:{name}",
                name=f"cla-{name}",
                backend="clianything",
                kind={"cli"},
                description=row["description"],
                homepage=row.get("homepage"),
                category=CATEGORIES.get(row["category"], row["category"]),
                source={
                    "origin": f"{REPO}/blob/{pin}/{file}",
                    "commit": pin,
                    "generated_at": timestamp,
                    "version": row["version"],
                },
                install=dict(backend="clianything", **spec),
                requires=requires,
                tags=tags,
                license=license_id,
                auth=[{"kind": "api_key", "env": key}] if name in KEYS else [],
                settings=[{"name": key, "secret": True}] if name in KEYS else [],
                launchers=[row["entry_point"]] if group != "matrix" else [],
                skills=[{"kind": "url" if skill.startswith("https://") else "command", "value": skill}]
                if skill
                else [],
            )
            providers.append(provider.model_dump(mode="json", exclude_unset=True, exclude_none=True))
    destination.write_text(json.dumps(providers, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report.write_text(
        f"""---
this_file: issues/clianything-drift.md
---

# CLI-Anything skill drift

[Upstream tree]({REPO}/tree/{pin}) at `{pin}`. Reproduce with
`uv run python scripts/importers/clianything.py vendor/CLI-Anything`.

The 79 harness entries include {len(missing)} without a local agent-harness directory.
These are {", ".join(missing)}. External sources and PyPI can still exist.

The root LICENSE says Apache-2.0. Several package classifiers state MIT,
including GIMP, and others state GPLv3. The catalog records package declarations
where available, then the repository licence for local code. NOASSERTION
means the external licence is unknown. Please clarify the conflicting terms.

## Different or missing Git blobs

The following {len(drift)} pairs differ byte for byte or lack one copy.
For GIMP even the YAML name formatting differs. Please synchronise the
canonical and packaged files so installations receive the same instructions.

| Harness | Canonical | Packaged source |
| --- | --- | --- |
"""
        + "\n".join(drift)
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    generate(Path(sys.argv[1]), CATALOG / "sources/clianything.json", ROOT / "issues/clianything-drift.md")
