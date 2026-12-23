# this_file: tests/test_navidm.py
"""Offline connector catalog and pinned launches, plus isolated live lifecycle tests."""

import json
import os
from pathlib import Path

import pytest
from fakes import SH, executable

from clitwy.backends.navidm import NavidmBackend
from clitwy.core import errors
from clitwy.core.models import Profile

backend = NavidmBackend()
rows = {p.id.split(":")[1]: p for p in backend.catalog_import("")}


def test_pinned_connectors():
    assert len(rows) == 39
    assert sum(p.license.startswith("AGPL") for p in rows.values()) == 19
    assert rows["instagram"].install.runtime == "python"
    assert rows["whatsapp"].install.package == "@thenavidm/whatsapp-mcp"
    assert rows["reddit-research-agent"].kind == {"mcp"}
    assert sum("exit_codes" in p.health for p in rows.values()) == 36
    assert rows["bluesky"].health["exit_codes"]["7"] == "rate limited"
    assert rows["bluesky"].source.version == "2.1.0"
    assert all(p.source.commit for p in rows.values())


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in (
        "HOME",
        "USERPROFILE",
        "CLITWY_HOME",
        "CLITW_HOME",
        "UV_TOOL_DIR",
        "UV_TOOL_BIN_DIR",
        "npm_config_prefix",
        "npm_config_cache",
    ):
        monkeypatch.setenv(key, str(tmp_path / key))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("WISE_READ_ONLY", raising=False)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    from clitwy.backends.navidm import auth
    from clitwy.runtimes import node
    from clitwy.secrets import profiles, store

    monkeypatch.setattr(node, "probe", lambda binary, *args: "v22.14.0" if binary == "node" else "10.0.0")
    monkeypatch.setattr(profiles, "KeyringStore", store.FileStore)
    monkeypatch.setattr(auth, "KeyringStore", store.FileStore)
    executable(
        tmp_path / "npx",
        """if [ "$5" = doctor ]; then
    test "$6" = --json && test "$npm_config_offline" = true || exit 1
    cat "$FIXTURE"
    exit 10
fi
echo "<output>$* $WISE_API_TOKEN</output>"
exit "${EXIT:-0}"
""",
    )
    system = [str(Path(SH).parent)] if os.name == "nt" else ["/usr/bin", "/bin"]
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path), *system]))
    monkeypatch.setenv("FIXTURE", str(Path(__file__).parent / "fixtures/navidm/bluesky/doctor.json"))
    return Profile(provider_id="navidm:wise")


def test_node20_when_unavailable_then_typed_error(fake, monkeypatch):
    monkeypatch.setattr("clitwy.runtimes.node.probe", lambda *args: "v20.0.0")
    with pytest.raises(errors.PrereqMissing, match="node>=22"):
        backend.status(rows["wise"], fake)


def test_npx_lifecycle_and_doctor(fake):
    p = rows["wise"]
    assert not backend.status(p, fake).installed
    assert backend.install(p, {}).state == "succeeded"
    state = backend.status(p, fake)
    assert state.installed and state.health["matches"] and state.auth.state == "unconfigured"
    assert state.health["doctor"]["exit_code"] == 10
    assert backend.upgrade(p, {}).state == "succeeded"
    assert backend.uninstall(p, {}).state == "succeeded"
    assert not backend.status(p, fake).installed


def test_launch_and_read_only(fake, capfd):
    p = rows["wise"]
    fake.env["WISE_API_TOKEN"] = "fixture-secret"
    output = backend.run(p, fake, ["tools"], capture=False)
    assert output.stdout == "<output>-y -p @thenavidm/wise-mcp-cli@1.2.0 wise-cli tools --agent [REDACTED]</output>\n"
    assert capfd.readouterr().out == output.stdout
    assert backend.serve_command(p, fake).model_dump() == {
        "command": "npx",
        "args": ["-y", "-p", "@thenavidm/wise-mcp-cli@1.2.0", "wise-mcp"],
        "env": {"WISE_READ_ONLY": "1"},
    }
    fake.env["WISE_READ_ONLY"] = "0"
    assert backend.serve_command(p, fake).env == {"WISE_READ_ONLY": "0"}


@pytest.mark.parametrize(
    ("exit_code", "error"), [(4, errors.AuthRequired), (7, errors.RateLimited), (10, errors.Unconfigured)]
)
def test_run_when_connector_fails_then_typed_error(fake, monkeypatch, exit_code, error):
    monkeypatch.setenv("EXIT", str(exit_code))
    with pytest.raises(error):
        backend.run(rows["wise"], fake, ["tools"], capture=True)


def test_credentials_and_named_accounts(fake, monkeypatch):
    from clitwy.secrets.profiles import get_profile, resolve_env

    monkeypatch.setattr("clitwy.backends.navidm.auth.getpass", lambda prompt: "fixture-secret")
    assert backend.auth_login(rows["wise"], fake, {}).state == "succeeded"
    assert "fixture-secret" not in fake.model_dump_json()
    assert resolve_env(rows["wise"], fake)[0]["WISE_API_TOKEN"] == "fixture-secret"
    assert backend.auth_logout(rows["wise"], fake, {}).state == "succeeded"
    assert not fake.env
    p = rows["bluesky"]
    accounts = json.dumps([{"handle": "example.invalid", "app_password": "test-value"}])
    profile = Profile(provider_id=p.id, name="work")
    assert backend.auth_login(p, profile, {"env": {"BLUESKY_ACCOUNTS": accounts}}).state == "succeeded"
    assert resolve_env(p, get_profile(p.id, "work"))[0]["BLUESKY_ACCOUNTS"] == accounts
    assert not get_profile(p.id).env
    assert backend.auth_login(p, profile, {"env": {"BLUESKY_ACCOUNTS": "[]"}}).state == "failed"


def test_logout_when_profile_copied_then_only_copy_loses_access(fake, monkeypatch):
    from clitwy.secrets.profiles import get_profile, resolve_env
    from clitwy.services.profile_service import profile_copy

    p = rows["bluesky"]
    key = "BLUESKY_APP_PASSWORD"
    monkeypatch.delenv(key, raising=False)
    prod = Profile(provider_id=p.id, name="prod")
    assert backend.auth_login(p, prod, {"env": {key: "fixture-secret"}}).state == "succeeded"
    profile_copy(p.id, "prod", "test")
    copy = get_profile(p.id, "test")
    assert resolve_env(p, copy)[0][key] == "fixture-secret"
    assert backend.auth_logout(p, copy, {}).state == "succeeded"
    assert key not in resolve_env(p, get_profile(p.id, "test"))[0]
    assert resolve_env(p, get_profile(p.id, "prod"))[0][key] == "fixture-secret"


def test_loopback_token_file_and_paste(fake, monkeypatch, tmp_path):
    from clitwy.secrets.profiles import resolve_env

    p = rows["threads"]
    account = Profile(provider_id=p.id)
    assert backend.auth_login(p, account, {}).state == "succeeded"
    assert account.options["token_file"] == str(tmp_path / ".threads-mcp/tokens.json")
    p = rows["google-photos"]
    account = Profile(provider_id=p.id)
    monkeypatch.setattr("clitwy.backends.navidm.auth.getpass", lambda prompt: "refresh-test")
    assert backend.auth_login(p, account, {}).state == "succeeded"
    assert resolve_env(p, account)[0]["GOOGLE_PHOTOS_REFRESH_TOKEN"] == "refresh-test"


def test_pinned_skill(monkeypatch):
    import httpx

    doc = "---\nname: original\ndescription: A connector\n---\n## Install\nwise-cli install claude-code\n## Tools\nwise-cli tools\n"
    monkeypatch.setattr(
        httpx, "get", lambda url, timeout: httpx.Response(200, request=httpx.Request("GET", url), text=doc)
    )
    skill = backend.skill(rows["wise"])
    assert "install claude-code" not in skill.markdown
    assert "clitwy install navidm:wise" in skill.markdown and "clitwy run navidm:wise tools" in skill.markdown


@pytest.mark.node
@pytest.mark.parametrize("slug", ["wise", "bluesky", "facebook", "tiktok", "youtube", "whatsapp", "instagram"])
def test_isolated_global_lifecycle(slug):
    p = rows[slug]
    profile = Profile(provider_id=p.id)
    assert backend.install(p, {"mode": "global"}).state == "succeeded"
    try:
        assert backend.status(p, profile).installed
        args = {"instagram": ["--version"], "whatsapp": ["version"]}.get(slug, ["tools"])
        assert backend.run(p, profile, args, capture=True).stdout.strip()
    finally:
        assert backend.uninstall(p, {}).state == "succeeded"


def test_account_values_in_subprocess_output_are_masked(fake, monkeypatch, tmp_path):
    p = rows["bluesky"].model_copy(update={"health": {"exit_codes": {}}})
    profile = Profile(
        provider_id=p.id,
        env={"BLUESKY_ACCOUNTS": json.dumps([{"app_password": "sensitive", "extra": {"token": "nested-test"}}])},
    )
    executable(
        tmp_path / "npx",
        """echo '{"token":"nested-test"}'
echo sensitive >&2
exit "${EXIT:-0}"
""",
    )
    result = backend.run(p, profile, ["tools"], capture=True)
    assert result.data == {"token": "[REDACTED]"}
    assert result.stderr.strip() == "[REDACTED]"
    monkeypatch.setenv("EXIT", "4")
    with pytest.raises(errors.AuthRequired) as failure:
        backend.run(p, profile, ["tools"], capture=True)
    assert "sensitive" not in str(failure.value)


@pytest.mark.parametrize("slug", ["fal-ai", "flodesk", "gumroad"])
def test_skill_with_single_level_headings_keeps_usage(slug, monkeypatch):
    import httpx

    doc = f"---\nname: original\ndescription: Connector\n---\n# Discovery\n{slug}-cli tools\n# Install\nnpm i -g package\n"
    monkeypatch.setattr(
        httpx, "get", lambda url, timeout: httpx.Response(200, request=httpx.Request("GET", url), text=doc)
    )
    markdown = backend.skill(rows[slug]).markdown
    assert f"clitwy run navidm:{slug} tools" in markdown and "npm i" not in markdown


def test_replaced_launcher_cannot_receive_profile_credentials(fake, tmp_path, monkeypatch):
    from clitwy.backends.navidm import installed
    from clitwy.backends.navidm.install import binary
    from clitwy.runtimes import node

    monkeypatch.setattr(node, "probe", lambda binary, *args: "v22.14.0" if binary == "node" else str(tmp_path))
    p = rows["wise"]

    def simulate_install(provider, row):
        from clitwy.backends.navidm.install import _module

        mod = _module(row)
        mod.mkdir(parents=True)
        (mod / "package.json").write_text(json.dumps({"name": row["package"], "version": row["version"]}))
        for name in provider.launchers:
            path = binary(row, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#!/bin/sh\nexit 0")
            path.chmod(0o755)

    monkeypatch.setattr("clitwy.backends.navidm.install._npm", simulate_install)
    assert backend.install(p, {"mode": "global"}).state == "succeeded"
    assert installed(p)
    binary({"mode": "global", "prefix": str(tmp_path)}, "wise-cli").write_text("#!/bin/sh\necho changed")
    assert not installed(p)
    assert not backend.status(p, fake).installed
    with pytest.raises(errors.NotInstalled):
        backend.run(p, fake, ["tools"], capture=True)
    assert backend.uninstall(p, {}).state == "failed"
