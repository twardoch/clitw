# this_file: tests/test_contracts.py
"""Wave 0 contracts used by all provider lanes."""

import json
from importlib.resources import files

import pytest
from pydantic import ValidationError

from clitwy.backends.base import Backend, BackendRegistry
from clitwy.core import errors
from clitwy.core.models import (
    AuthState,
    Exposure,
    InstallState,
    Job,
    JobEvent,
    MCPInstall,
    OpenAPIInstall,
    PackageInstall,
    Profile,
    Provider,
    RunResult,
    RuntimeReport,
    SecretRef,
    ServeSpec,
)

SOURCE = {"origin": "fixture", "version": "1", "generated_at": "2026-01-01T00:00:00Z"}


def record(backend, **spec):
    return {
        "id": f"{backend}:test",
        "name": "Test",
        "backend": backend,
        "kind": ["cli"],
        "source": SOURCE,
        "license": "MIT",
        "install": {"backend": backend, **spec},
    }


@pytest.mark.parametrize(
    ("backend", "spec", "bad"),
    [
        ("mcp", {"url": "https://example.org/mcp"}, {"command": "extra"}),
        ("mcp", {"command": "server"}, {"command": ""}),
        ("openapi", {"spec": "https://example.org/api.json"}, {"spec": ""}),
        ("graphql", {"url": "https://example.org/graphql"}, {"url": "file:///tmp/test"}),
        ("opencli", {"site": "news"}, {"site": ""}),
        ("opencli", {"plugin": "owner/plugin"}, {"site": "extra"}),
        ("navidm", {"runtime": "npm", "package": "@thenavidm/demo", "version": "1.0.0"}, {"package": "-x"}),
        ("navidm", {"runtime": "python", "repo": "instagram-mcp"}, {"runtime": "npm"}),
        ("navidm", {"runtime": "go", "repo": "whatsapp-mcp"}, {"repo": ""}),
        ("clianything", {"kind": "harness", "subdirectory": "Tools/UEAtelierCli"}, {"subdirectory": "../gimp"}),
        ("clianything", {"kind": "package", "manager": "uv", "package": "gimp"}, {"manager": "sh"}),
        ("clianything", {"kind": "bundle", "members": ["cla:gimp"]}, {"members": []}),
        ("local", {"command": "demo", "args": ["show"]}, {"command": " "}),
    ],
)
def test_provider_when_install_spec_changes_then_revalidate(backend, spec, bad):
    provider = Provider.model_validate(record(backend, **spec))
    assert Provider.model_validate_json(provider.model_dump_json()) == provider
    with pytest.raises(ValidationError):
        Provider.model_validate(record(backend, **(spec | bad)))


@pytest.mark.parametrize(
    "changes",
    [
        {"backend": "local"},
        {"kind": []},
        {"auth": [{"kind": "api_key"}]},
        {"id": "bad id"},
        {"source": SOURCE | {"version": None}},
        {"license": None},
        {"unexpected": True},
    ],
)
def test_provider_when_inconsistent_then_reject(changes):
    with pytest.raises(ValidationError):
        Provider.model_validate(record("opencli", site="docs") | changes)


def test_profile_preserves_secret_refs_and_literals():
    ref = SecretRef(path="clitwy/local:test/work/API_KEY")
    profile = Profile(provider_id="local:test", name="work", env={"API_KEY": ref, "MODE": "dev"})
    assert Profile.model_validate_json(profile.model_dump_json()) == profile
    with pytest.raises(ValidationError):
        SecretRef(path="clitwy/local:test/../API_KEY")


@pytest.mark.parametrize("name", ["..", ".", "a/b", r"a\b", "C:temp", " ", "name.", "bad\x00name"])
def test_profile_names_reject_unsafe_paths(name):
    with pytest.raises(ValidationError):
        Profile(provider_id="local:test", name=name)
    with pytest.raises(ValidationError):
        Exposure(provider_id="local:test", agent="test", profile=name, mode="none")
    with pytest.raises(ValidationError):
        SecretRef(path=f"clitwy/local:test/{name}/API_KEY")


class FakeBackend:
    id = "local"

    def available(self):
        return RuntimeReport(available=True)

    def catalog_import(self, pin):
        return [Provider.model_validate(record("local", command="demo"))]

    def status(self, provider, profile):
        return InstallState(installed=True)

    def install(self, provider, opts):
        return Job(kind="install", provider_id=provider.id)

    upgrade = uninstall = install

    def auth_login(self, provider, profile, opts):
        return Job(kind="login", provider_id=provider.id)

    auth_logout = auth_refresh = auth_login

    def auth_status(self, provider, profile):
        return AuthState(state="authenticated")

    def run(self, provider, profile, argv, *, capture):
        return RunResult(exit_code=0, data=argv if capture else None)

    def serve_command(self, provider, profile):
        return ServeSpec(command="demo")

    def skill(self, provider):
        return None


def test_registry_when_backend_registered_then_route_jobs():
    backend: Backend = FakeBackend()
    assert isinstance(backend, Backend)
    registry = BackendRegistry()
    registry.register(backend)
    (provider,) = registry.get("local").catalog_import("1")
    profile = Profile(provider_id=provider.id)
    job = backend.auth_refresh(provider, profile, {})
    job.events.append(JobEvent(kind="result", data={"ok": True}))
    assert Job.model_validate_json(job.model_dump_json()) == job
    assert backend.run(provider, profile, ["show"], capture=True).data == ["show"]
    with pytest.raises(ValueError):
        registry.register(backend)
    with pytest.raises(KeyError):
        registry.get("missing")


@pytest.mark.parametrize(
    ("error", "code", "status"),
    [
        (errors.AuthRequired, 77, 401),
        (errors.Unconfigured, 78, 422),
        (errors.RateLimited, 75, 429),
        (errors.BridgeUnavailable, 69, 503),
        (errors.PrereqMissing, 69, 424),
        (errors.NotInstalled, 66, 404),
        (errors.WriteBlocked, 77, 403),
    ],
)
def test_error_when_raised_then_map_to_cli_and_http(error, code, status):
    exc = error("example")
    assert isinstance(exc, errors.ClitwyError)
    assert (exc.exit_code, exc.http_status, str(exc)) == (code, status, "example")


@pytest.mark.parametrize("backend", ["mcp", "openapi"])
def test_install_round_trip_preserves_legacy_fields(backend: str) -> None:
    catalog = json.loads(files(f"clitwy.{backend}").joinpath("catalog.json").read_text(encoding="utf-8"))
    for name, entry in catalog.items():
        spec = {key: value for key, value in entry.items() if key not in {"legacy", "description", "docs"}}
        if backend == "openapi":
            spec["spec"] = spec.pop("source")
        model = MCPInstall if backend == "mcp" else OpenAPIInstall
        install = model.model_validate({"backend": backend, **spec})
        assert json.loads(install.model_dump_json(exclude_unset=True)) == {"backend": backend, **spec}, name


@pytest.mark.parametrize(
    ("manager", "package"),
    [
        ("npm", "--foo/bar"),
        ("npm", "owner/repo"),
        ("uv", "@owner/repo"),
        ("pipx", "../pkg"),
        ("cargo", "foo;bar"),
        ("brew", "--formula"),
        ("brew", "owner/repo"),
    ],
)
def test_package_rejects_unsafe_or_unexpected_names(manager, package):
    with pytest.raises(ValidationError):
        PackageInstall(backend="clianything", kind="package", manager=manager, package=package)
