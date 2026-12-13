# this_file: src/clitwy/agents/skill_sources.py
"""Read packaged or upstream instructions and build skills from installed discovery."""

import re
import sysconfig
from importlib.resources import files
from pathlib import Path

import yaml

from clitwy.core.errors import Unconfigured
from clitwy.core.models import Profile, Provider, SkillDoc

SPECIAL = ("clitwy", "cli-anything", "opencli-usage")


def parse(markdown: str) -> SkillDoc:
    parts = re.split(r"^---[ \t]*\r?$", markdown, maxsplit=2, flags=re.MULTILINE)
    try:
        meta = yaml.safe_load(parts[1]) if len(parts) == 3 and not parts[0] and parts[2].strip() else None
    except yaml.YAMLError:
        meta = None
    if not isinstance(meta, dict) or not all(
        isinstance(meta.get(key), str) and meta[key].strip() for key in ("name", "description")
    ):
        raise Unconfigured("Expected SKILL.md frontmatter with name, description and a body")
    if len(meta["name"]) > 64 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", meta["name"]):
        raise Unconfigured("Invalid SKILL.md frontmatter name")
    return SkillDoc(name=meta["name"], markdown=markdown)


def package_skill(package: str, relative: str) -> SkillDoc:
    """Read an installed resource without treating the resource path as a command."""
    if Path(relative).anchor or ".." in Path(relative).parts:
        raise ValueError("Skill path must stay inside the package")
    return parse(files(package).joinpath(relative).read_text(encoding="utf-8"))


def _special(name: str) -> SkillDoc:
    if name == "clitwy":
        path = Path(__file__).resolve().parents[3] / "skills/clitwy/SKILL.md"
        if not path.is_file():
            path = Path(sysconfig.get_path("data")) / "share/clitwy/skills/clitwy/SKILL.md"
        return parse(path.read_text(encoding="utf-8"))
    if name == "cli-anything":
        from clitwy.backends.clianything import CLIAnythingBackend

        return parse(CLIAnythingBackend().meta_skill().markdown)
    if name == "opencli-usage":
        from clitwy.backends.opencli import OpenCLIBackend

        return parse(OpenCLIBackend().upstream_skill(name).markdown)
    raise Unconfigured(f"Unknown skill {name}")


def slug(name: str) -> str:
    return "clitwy-" + re.sub("[^a-z0-9]+", "-", name.lower()).strip("-")


def document(provider: Provider | str) -> SkillDoc:
    """Manual commands are guidance only. Delegate vendor URLs to the pinned backend."""
    if isinstance(provider, str):
        return _special(provider)
    for source in provider.skills[:1]:
        if source.kind == "command":
            raise Unconfigured(f"Manual skill installation required: {source.value}")
        if source.kind == "path":
            if source.value.startswith("package:"):
                package, path = source.value.removeprefix("package:").split("/", 1)
                return package_skill(package, path)
            return parse(Path(source.value).expanduser().read_text(encoding="utf-8"))

    from clitwy.backends import get_backend

    backend = get_backend(provider.backend)
    if provider.backend in {"navidm", "opencli", "clianything"}:
        doc = backend.skill(provider)
        if not doc:
            raise Unconfigured(f"No skill for {provider.id}")
        return parse(doc.markdown)

    auth = ", ".join(a.env or a.kind for a in provider.auth) or "none declared"
    run = f"clitwy run {provider.id}"
    body = f"Run `{run} --help` before use."
    profile = Profile(provider_id=provider.id)
    if provider.backend != "local" or "mcp" in provider.kind:
        body = f"Run `{run} --list` and `{run} TOOL --help` before use."
        if backend.status(provider, profile).installed:
            result = backend.run(provider, profile, ["--list", "--compact", "--json"], capture=True)
            if (
                result.exit_code
                or not isinstance(result.data, list)
                or not all(isinstance(t, str) and re.fullmatch(r"[\w.:-]+", t) for t in result.data)
            ):
                raise Unconfigured(f"Cannot discover tools for {provider.id}")
            body += "\n\n" + "\n".join(f"- `{tool}`" for tool in result.data)
    return parse(
        f"---\nname: {slug(provider.id)}\ndescription: Use {provider.id} through clitwy.\n---\n"
        f"# {provider.id}\n\nAuthentication: {auth}.\n\n{body}\n\n"
        "Confirm paid, destructive or external actions first. Never print secrets.\n"
    )
