# this_file: scripts/importers/navidm.py
"""Read pinned Git objects and isolated <slug>-cli agent-context --json captures."""

import argparse
import io
import json
import os
import subprocess
import tarfile
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from clitwy.core.models import Provider

CATALOG = Path(__file__).resolve().parents[2] / "src/clitwy/catalog"
UNPUBLISHED = {"bluesky": "2.1.0", "facebook": "0.4.0", "tiktok": "2.1.1", "youtube": "3.1.0"}
TOKEN_FILES = {
    "facebook": "~/.facebook-mcp/pages.json",
    "google-search-console": "~/.google-search-console-mcp/tokens.json",
    "mastodon": "~/.mastodon-mcp/accounts.json",
    "threads": "~/.threads-mcp/tokens.json",
    "youtube": "~/.youtube-mcp-cli/channels.json",
}


def _metadata(manifest: dict, context: dict) -> list[dict]:
    config = manifest["user_config"]
    settings = {}
    for key, expr in manifest["server"]["mcp_config"].get("env", {}).items():
        item = config.get(expr.removeprefix("${user_config.").removesuffix("}"))
        if item:
            settings[key] = {
                "name": key,
                "description": item.get("description", ""),
                "secret": item.get("sensitive", False),
                "required": item.get("required", False),
            }
    for item in context["settings"]:
        key = item["env"]
        field = settings.setdefault(key, {"name": key})
        field.update(
            description=item.get("description", ""), secret=field.get("secret", False) or item.get("secret", False)
        )
    return list(settings.values())


def _capture(repo: Path, commit: str, launcher: str, entry: str) -> bytes:
    """Build the pinned tree outside the checkout and run with no inherited credentials."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = {"HOME": tmp, "PATH": os.environ["PATH"], "npm_config_prefix": str(root / "prefix")}
        data = subprocess.check_output(["git", "-C", str(repo), "archive", commit], env=env, timeout=60)
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(root, filter="data")
        for command in (
            ["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
            ["node", "node_modules/typescript/bin/tsc"],
        ):
            subprocess.run(command, cwd=root, env=env, check=True, timeout=300)
        (root / launcher).symlink_to(entry)
        return subprocess.check_output(["node", launcher, "agent-context", "--json"], cwd=root, env=env, timeout=30)


def _provider(repo: Path, pin: dict, captures: Path, capture: bool = False) -> Provider:
    commit = pin["source_commit"]
    slug = repo.name.removesuffix("-cli").removesuffix("-mcp")
    origin = f"https://github.com/thenavidm/{repo.name}"
    git = ["git", "-C", str(repo), "show"]

    def read(path: str) -> str:
        return subprocess.check_output([*git, f"{commit}:{path}"], encoding="utf-8")

    timestamp = subprocess.check_output([*git, "-s", "--format=%cI", commit], text=True).strip()
    version = pin["version"]
    health = {}
    kind = {"cli", "mcp"}
    if "python" in pin:
        pkg = tomllib.loads(read("pyproject.toml"))["project"]
        if not read(pkg["license"]["file"]).strip().startswith("MIT License"):
            raise ValueError("Check Instagram licence")
        license_id = "MIT"
        bins = list(pkg["scripts"])
        install = {"backend": "navidm", "runtime": "python", "repo": origin}
        requires = [
            {"kind": "runtime", "name": "uv"},
            {"kind": "runtime", "name": "python", "version": pkg["requires-python"]},
        ]
        settings = [
            {"name": "IG_ACCESS_TOKEN", "secret": True},
            {"name": "IG_USER_ID"},
            {"name": "IG_ACCOUNTS_FILE"},
            {"name": "IG_READ_ONLY"},
        ]
    else:
        pkg = json.loads(read("npm/package.json" if slug == "whatsapp" else "package.json"))
        bins = list(pkg["bin"])
        license_id = pkg["license"]
        install = {"backend": "navidm", "runtime": "npm", "package": pkg["name"], "version": version}
        engine = pkg["engines"]["node"]
        requires = [{"kind": "runtime", "name": "node", "version": ">=22" if engine == ">=20" else engine}]
        if slug == "whatsapp":
            requires.append({"kind": "runtime", "name": "go", "version": ">=1.26"})
            settings = []
        elif slug == "reddit-research-agent":
            kind = {"mcp"}
            settings = [{"name": "REDDIT_CLIENT_ID"}, {"name": "REDDIT_CLIENT_SECRET", "secret": True}]
        else:
            launcher = f"{slug}-cli"
            path = captures / f"{launcher}.json"
            raw = _capture(repo, commit, launcher, pkg["bin"][launcher]) if capture else path.read_bytes()
            context = json.loads(raw)
            if (
                context["binaries"]["cli"] != launcher
                or context["version"] != version
                or any(s.get("set") or (s.get("secret") and s.get("value")) for s in context["settings"])
            ):
                raise ValueError(f"Expected clean agent-context for {slug} {version}")
            settings = _metadata(json.loads(read("desktop-extension/manifest.json")), context)
            health["exit_codes"] = context["exit_codes"]
            if capture:
                path.write_bytes(raw)
        if UNPUBLISHED.get(slug) == version:
            requires.append({"kind": "runtime", "name": "git"})
            health["source_build"] = True
    if pkg["name"] != pin.get("npm", pin.get("python")) or pkg["version"] != version:
        raise ValueError(f"Package pin mismatch in {repo.name}")
    auth = [
        {"kind": "api_key", "env": s["name"]}
        for s in settings
        if s.get("secret") and not s["name"].endswith(("_ACCOUNTS", "_HTTP_TOKEN"))
    ]
    if slug in TOKEN_FILES or slug in {"google-photos", "tiktok"}:
        auth.insert(0, {"kind": "oauth", "flow": "loopback-tool"})
        if slug in TOKEN_FILES:
            health["token_file"] = TOKEN_FILES[slug]
    skills = [{"kind": "generated"}]
    description = pkg["description"]
    if slug != "whatsapp":
        meta = yaml.safe_load(read("SKILL.md").split("---", 2)[1])
        description = " ".join(meta["description"].split())
        skills = [
            {"kind": "url", "value": f"https://raw.githubusercontent.com/thenavidm/{repo.name}/{commit}/SKILL.md"}
        ]
    if slug in {"apple-photos", "imessage"}:
        requires.append({"kind": "platform", "name": "macos"})
    return Provider(
        id=f"navidm:{slug}",
        name=f"navidm-{slug}",
        backend="navidm",
        kind=kind,
        description=description,
        license=license_id,
        launchers=bins,
        homepage=origin,
        docs=f"{origin}/blob/{commit}/README.md",
        source={"origin": origin, "commit": commit, "version": version, "generated_at": timestamp},
        requires=requires,
        settings=settings,
        auth=auth or [{"kind": "custom" if slug == "whatsapp" else "none"}],
        install=install,
        skills=skills,
        health=health,
    )


def generate(checkout: Path, captures: Path, destination: Path, *, capture: bool = False) -> None:
    pins = tomllib.loads((CATALOG / "pins.toml").read_text())["thenavidm"]
    providers = []
    for name, pin in pins.items():
        if capture:
            print(f"{len(providers) + 1}/{len(pins)} {name}", flush=True)
        p = _provider(checkout / name, pin, captures, capture)
        providers.append(p.model_dump(mode="json", exclude_unset=True) | {"kind": sorted(p.kind)})
    destination.write_text(json.dumps(providers, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("captures", type=Path, help="directory of agent-context JSON files")
    parser.add_argument("--capture", action="store_true", help="rebuild captures with npm ci and TypeScript")
    parser.add_argument("--output", type=Path, default=CATALOG / "sources/navidm.json")
    args = parser.parse_args()
    generate(args.checkout, args.captures, args.output, capture=args.capture)
