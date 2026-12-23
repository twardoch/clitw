# this_file: tests/test_skills.py
"""Skills must be opt-in, safe to refresh and removable in isolated homes."""

import sys
from pathlib import Path

import pytest

from clitwy.agents import skills
from clitwy.agents.skill_sources import package_skill
from clitwy.backends.local import LocalBackend
from clitwy.core.errors import Unconfigured, WriteBlocked
from clitwy.core.models import Provider, SkillSource

DOC = "---\nname: demo\ndescription: Use demo.\n---\n# Demo\n"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "legacy"))
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def provider():
    return Provider(
        id="local:demo",
        name="demo",
        backend="local",
        kind={"cli"},
        source={"origin": "fixture", "version": "1", "generated_at": "2026-01-01T00:00:00Z"},
        install={"backend": "local", "command": sys.executable},
    )


def test_skill_sources(provider, tmp_path, monkeypatch):
    path = tmp_path / "SKILL.md"
    path.write_text(DOC)
    provider.skills = [SkillSource(kind="path", value=str(path))]
    assert skills.document(provider).markdown == DOC
    monkeypatch.syspath_prepend(str(tmp_path))
    package = tmp_path / "example_skills"
    package.mkdir()
    (package / "__init__.py").touch()
    (package / "SKILL.md").write_text(DOC)
    assert package_skill("example_skills", "SKILL.md").markdown == DOC
    with pytest.raises(ValueError):
        package_skill("example_skills", "../SKILL.md")
    path.write_text("---\nname: demo\n---\nBad")
    with pytest.raises(Unconfigured, match="frontmatter"):
        skills.document(provider)
    provider.skills = [SkillSource(kind="command", value="touch executed")]
    with pytest.raises(Unconfigured, match="touch executed"):
        skills.install(provider, "claude-code")
    assert not Path("executed").exists()


def test_generated_from_stdio(provider, tmp_path):
    server = tmp_path / "fixture.py"
    server.write_text(
        "from mcp.server.mcpserver import MCPServer\n"
        "mcp = MCPServer('Demo')\n"
        "@mcp.tool()\n"
        "def projects() -> str: return 'demo'\n"
        "mcp.run()\n"
    )
    provider.kind = {"mcp"}
    provider.install.args = [str(server)]
    assert LocalBackend().install(provider, {}).state == "succeeded"
    assert skills.document(provider).markdown == (
        "---\nname: clitwy-local-demo\ndescription: Use local:demo through clitwy.\n---\n"
        "# local:demo\n\nAuthentication: none declared.\n\n"
        "Run `clitwy run local:demo --list` and `clitwy run local:demo TOOL --help` before use.\n\n"
        "- `projects`\n\nConfirm paid, destructive or external actions first. Never print secrets.\n"
    )


@pytest.mark.parametrize("copy", [True, False])
def test_refresh_and_protect_edits(provider, tmp_path, monkeypatch, copy):
    if copy:
        monkeypatch.setattr(skills, "WINDOWS", True)

        def denied(*args):
            raise PermissionError

        monkeypatch.setattr(Path, "symlink_to", denied)
    source = tmp_path / "SKILL.md"
    source.write_text(DOC)
    provider.skills = [SkillSource(kind="path", value=str(source))]
    path = tmp_path / ".claude/skills/clitwy-local-demo/SKILL.md"
    assert skills.install(provider, "claude-code", dry_run=True)
    assert not path.parent.exists()
    assert skills.install(provider, "claude-code")
    assert path.is_symlink() != copy
    assert skills.installed(provider, "claude-code")
    assert not skills.install(provider, "claude-code")
    provider.source.version = "2"
    source.write_text(DOC + "Upgraded")
    assert skills.list_skills({provider.id: provider})[0]["stale"]
    assert skills.sync(provider)
    assert "Upgraded" in path.read_text()
    assert not skills.list_skills({provider.id: provider})[0]["stale"]
    path.write_text("custom")
    for action in (skills.remove, skills.install):
        with pytest.raises(WriteBlocked):
            action(provider, "claude-code")
    assert path.read_text() == "custom"


def test_self_skill_and_unowned_directory(tmp_path):
    path = tmp_path / ".claude/skills/clitwy-clitwy/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("private")
    for action in (skills.install, skills.remove):
        with pytest.raises(WriteBlocked):
            action("clitwy", "claude-code")
    assert path.read_text() == "private"
    path.unlink()
    path.parent.rmdir()
    skills.install("clitwy", "claude-code")
    assert "clitwy catalog" in path.read_text()
    backing = path.resolve()
    skills.remove("clitwy", "claude-code")
    assert not path.parent.exists() and not backing.exists()


@pytest.mark.parametrize("name", ["cli-anything", "opencli-usage"])
def test_opt_in_meta_skill(name, monkeypatch):
    from clitwy.agents.skill_sources import parse
    from clitwy.backends.clianything import CLIAnythingBackend
    from clitwy.backends.opencli import OpenCLIBackend

    monkeypatch.setattr(CLIAnythingBackend, "meta_skill", lambda self: parse(DOC))
    monkeypatch.setattr(OpenCLIBackend, "upstream_skill", lambda self, key: parse(DOC))
    assert not skills.installed(name, "codex")
    skills.install(name, "codex")
    assert skills.installed(name, "codex")
    skills.remove(name, "codex")
    assert not skills.installed(name, "codex")


def test_skill_cli(tmp_path, monkeypatch):
    import json

    from typer.testing import CliRunner

    from clitwy.cli import app

    monkeypatch.delenv("CLITW_HOME")

    def cli(*args):
        result = CliRunner().invoke(app, ["--json", "skill", *args])
        assert result.exit_code == 0, (result.exception, result.output)
        return json.loads(result.stdout)

    assert cli("show", "clitwy")["name"] == "clitwy"
    assert cli("install", "clitwy", "--to", "claude-code")
    assert cli("ls")[0]["provider"] == "clitwy"
    assert cli("sync") == []
    assert cli("rm", "clitwy", "--from", "claude-code")
    assert cli("ls") == []


def test_skill_help_and_expose(tmp_path):
    import re

    from typer.testing import CliRunner

    from clitwy.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["agent", "expose", "clitwy", "--as", "skill", "--to", "claude-code"])
    assert result.exit_code == 0, (result.exception, result.output)
    text = (tmp_path / ".claude/skills/clitwy-clitwy/SKILL.md").read_text()
    help_text = runner.invoke(app, ["--help"]).stdout
    examples = re.findall(r"(?:`|^)clitwy ([^`\n]+)", text, re.MULTILINE)
    commands = {example.split()[0] for example in examples}
    assert {"catalog", "install", "auth", "profile", "agent", "gui"} <= commands
    for cmd in commands:
        assert re.search(rf"\b{cmd}\b", help_text), cmd

    for example in examples:
        args = example.split()
        depth = 2 if args[0] in {"agent", "profile", "skill", "mcp", "openapi"} else 1
        result = runner.invoke(app, [*args[:depth], "--help"])
        assert result.exit_code == 0, (example, result.output)
        # Arguments after the provider name belong to the provider.
        options = args[depth:] if args[0] != "run" else args[1:2]
        for flag in (arg for arg in options if arg.startswith("--")):
            assert flag in result.stdout, example


def test_upgrade_service_refreshes_skills(provider, tmp_path, monkeypatch):
    from clitwy.services import install_service

    source = tmp_path / "SKILL.md"
    source.write_text(DOC)
    provider.skills = [SkillSource(kind="path", value=str(source))]
    monkeypatch.setattr(install_service, "resolve", lambda _: provider)
    assert install_service.change("install", provider.id).state == "succeeded"
    skills.install(provider, "codex")
    source.write_text(DOC + "Upgraded")
    assert install_service.change("upgrade", provider.id).state == "succeeded"
    assert "Upgraded" in (tmp_path / ".agents/skills/clitwy-local-demo/SKILL.md").read_text()


def test_opencli_uses_generated_skill_before_manual_alternative():
    from clitwy.backends.opencli import OpenCLIBackend

    provider = OpenCLIBackend().catalog_import("")[0]
    assert f"clitwy run {provider.id}" in skills.document(provider).markdown


def test_project_skills_reject_redirected_ancestor(tmp_path, monkeypatch):
    project, outside = tmp_path / "project", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    monkeypatch.chdir(project)
    (project / ".cursor").symlink_to(outside, target_is_directory=True)
    for action in (skills.install, skills.remove):
        with pytest.raises(WriteBlocked):
            action("clitwy", "cursor", "project")
    with pytest.raises(WriteBlocked):
        skills.preflight("clitwy", "cursor", "project")
    assert not list(outside.iterdir())


@pytest.mark.parametrize("name", ["bad name with spaces", "../bad", "ab--cd", "-abc", "ABC", "a" * 65])
def test_bad_frontmatter_name(name):
    from clitwy.agents.skill_sources import parse

    with pytest.raises(Unconfigured, match="name"):
        parse(DOC.replace("name: demo", f"name: {name}"))


def test_linked_skill_when_windows_reports_extended_path_then_still_owned(monkeypatch):
    readlink = skills.os.readlink
    monkeypatch.setattr(skills.os, "readlink", lambda path: "\\\\?\\" + readlink(path).removeprefix("\\\\?\\"))
    skills.install("clitwy", "claude-code")
    assert skills.installed("clitwy", "claude-code")
    skills.remove("clitwy", "claude-code")
    assert not skills.installed("clitwy", "claude-code")
