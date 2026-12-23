# this_file: tests/test_catalog_service.py
"""Protect the offline provider catalog and its 2.x views."""

import json
from pathlib import Path
from time import perf_counter

import pytest
import yaml

from clitwy import health, health_probes
from clitwy.core.catalog import load_catalog
from clitwy.core.models import Provider
from clitwy.service_info import PRICING, service_catalog
from clitwy.services.catalog_service import CatalogService

ROOT = Path(__file__).parents[1]
PACKAGE = ROOT / "src/clitwy"
GOLDEN = ROOT / "tests/golden/2x"


def test_legacy_probes_share_the_health_module() -> None:
    assert health_probes is health.probes


def test_conversion_preserves_presets_metadata_and_probes(tmp_path: Path) -> None:
    import subprocess
    import sys

    subprocess.run([sys.executable, "scripts/convert_catalog.py", str(tmp_path)], cwd=ROOT, check=True)
    for artifact in ("sources/mcp.json", "sources/openapi.json", "pricing.yaml", "health.json", "providers.json"):
        load = json.loads if artifact.endswith(".json") else yaml.safe_load
        assert load((tmp_path / "catalog" / artifact).read_bytes()) == load(
            (PACKAGE / "catalog" / artifact).read_bytes()
        )
    providers = load_catalog(include_user=False)
    metadata = yaml.safe_load((PACKAGE / "services.yaml").read_text(encoding="utf-8"))
    recipes = health.catalog()
    assert json.loads((tmp_path / "catalog/health.json").read_bytes()) == recipes
    for backend, count in (("mcp", 141), ("openapi", 260)):
        path = f"{backend}/catalog.json"
        old = json.loads((PACKAGE / path).read_bytes())
        assert len(old) == count
        assert json.loads((tmp_path / path).read_bytes()) == old
        for name, row in old.items():
            provider = providers[f"{backend}:{name[4:].rsplit('-', 1)[0]}"]
            assert provider.pricing == {k: v for k, v in metadata[name].items() if k in PRICING}
            assert provider.health == recipes.get(name, {})
            assert provider.tags == metadata[name]["tags"]
            assert provider.description == metadata[name].get("info", row["description"])
            assert bool(provider.launchers) == (backend == "mcp" or bool(row["base"]))


def test_fizen_authentication() -> None:
    providers = load_catalog(include_user=False)
    mcp = providers["mcp:fizen"]
    assert mcp.launchers == ["mcx-fizen-mcpo"]
    assert mcp.install.url == "https://company.fizen.com/mcp"
    assert mcp.install.auth_mode == "oauth"
    api = providers["openapi:fizen"]
    assert api.launchers == ["mcx-fizen-apik"]
    assert api.install.spec == "https://fizen.com/docs/openapi.json"
    assert api.install.base == "https://api.app.fizen.com"
    assert api.install.auth == "apiKey:env:FIZEN_API_KEY,token:env:FIZEN_TOKEN"


def test_overlay_custom_provider_and_note(tmp_path: Path) -> None:
    path = tmp_path / "overlay.yaml"
    path.write_text("""
providers:
  - id: local:demo
    name: Demo
    backend: local
    kind: [cli]
    source: {origin: local, version: '1', generated_at: '2026-01-01T00:00:00Z'}
    install: {backend: local, command: demo}
    requires: [{kind: platform, name: linux}]
    license: MIT
overrides:
  mcp:octen:
    note: Example
    tags: [custom]
    pricing: {price: 5}
""")
    service = CatalogService(load_catalog(path), installed={"local:demo"})
    assert service.info("local:demo")["origin"] == "user"
    assert service.info("local:demo")["sources"]["tags"] == "user"
    assert CatalogService(load_catalog(path), installed=()).info("Demo")["availability"] == "user-defined"
    assert service.info("octen")["note"] == "Example"
    assert service.info("octen")["sources"]["price"] == "user"
    assert service.search(tags=["custom"], auth="api_key", backend="mcp", kind="cli")[0]["price"] == 5
    assert service.search(license="MIT", platform="linux", installed=True)[0]["name"] == "Demo"
    assert not service.search(platform="linux", installed=False)


@pytest.mark.parametrize(
    "data",
    [
        "[]",
        "overrides: {typo: {tags: []}}",
        "overrides: {mcp:octen: {tags: bad}}",
        "overrides: {mcp:octen: {pricing: {price: -1}}}",
        "providers: [{}]",
    ],
)
def test_invalid_overlay_fails(tmp_path: Path, data: str) -> None:
    path = tmp_path / "overlay.yaml"
    path.write_text(data)
    with pytest.raises(ValueError, match="overlay"):
        load_catalog(path)


def test_service_goldens_and_full_search() -> None:
    catalog = load_catalog(include_user=False)
    service = CatalogService(catalog, installed=())
    assert service.info("graphql:countries")["backend"] == "graphql"
    assert {row["name"]: row for row in service.search() if row["name"].startswith("mcx-")} == service_catalog(
        include_user=False, include_installed=False
    )
    rows = [service.info(name) for name in ("mcp:octen", "mcx-crates-io-apik")]
    assert {row["name"]: row for row in rows} == json.loads((GOLDEN / "info.json").read_bytes())
    assert {row["name"]: row for row in service.search("octen")} == json.loads((GOLDEN / "search.json").read_bytes())
    for backend in ("clianything", "opencli", "navidm"):
        source = json.loads((PACKAGE / f"catalog/sources/{backend}.json").read_bytes())
        assert source and {p["id"] for p in source} == {p.id for p in catalog.values() if p.backend == backend}
    start = perf_counter()
    results = service.search()
    assert perf_counter() - start < 0.1
    assert len(results) == len(catalog) == len({row["name"] for row in results})


def test_installed_ignores_held_and_disabled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clitwy.core.registry import binding_path, registry_dir, save_uninstalled, write

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    write(binding_path("mcp"), {"mcx-octen-mcpk": {"clitw_mcp": {}}, "mcx-aimlapi-mcpk": {"clitw_mcp": {"hold": True}}})
    write(binding_path("openapi"), {"mcx-crates-io-apik": {}})
    write(registry_dir() / "graphql.json", {"graphql:countries": "https://countries.trevorblades.com/"})
    save_uninstalled({"mcx-crates-io-apik"})
    service = CatalogService(load_catalog(include_user=False))
    assert [row["name"] for row in service.search(installed=True)] == ["Countries", "mcx-octen-mcpk"]


@pytest.mark.parametrize(
    "collision",
    [
        {"name": "mcx-octen-mcpk"},
        {"launchers": ["mcx-octen-mcpk"]},
        {"legacy_names": ["mcx-octen"]},
        {"name": "mcp:octen"},
    ],
)
def test_custom_provider_cannot_shadow_bundled_provider(tmp_path: Path, collision: dict) -> None:
    custom = {
        "id": "local:demo",
        "name": "Demo",
        "backend": "local",
        "kind": ["cli"],
        "source": {"origin": "local", "version": "1", "generated_at": "2026-01-01T00:00:00Z"},
        "install": {"backend": "local", "command": "demo"},
    }
    path = tmp_path / "overlay.yaml"
    path.write_text(yaml.safe_dump({"providers": [custom | collision]}))
    with pytest.raises(ValueError, match="overlay"):
        load_catalog(path)


@pytest.mark.parametrize("backend", ["local", "mcp"])
def test_installed_facet_tracks_local_command_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    import sys

    from clitwy.backends.local import LocalBackend
    from clitwy.backends.mcp import MCPBackend
    from clitwy.core.registry import binding_path, write

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    provider = Provider(
        id=f"{backend}:demo",
        name="mcx-demo-mcp",
        backend=backend,
        kind={"mcp"} if backend == "mcp" else {"cli"},
        source={"origin": "fixture", "version": "1", "generated_at": "2026-01-01T00:00:00Z"},
        install={"backend": backend, "command": sys.executable},
    )
    adapter = LocalBackend() if backend == "local" else MCPBackend()
    catalog = {provider.id: provider}
    assert adapter.install(provider, {}).state == "succeeded"
    assert [row["name"] for row in CatalogService(catalog).search(installed=True)] == [provider.name]
    provider.install.args.append("--version")
    assert not CatalogService(catalog).search(installed=True)
    write(binding_path("mcp"), {provider.name: {"clitw_mcp": {}}})
    assert not CatalogService(catalog).search(installed=True)


@pytest.mark.parametrize("backend", ["opencli", "navidm", "clianything"])
def test_vendor_installation_is_scoped_to_its_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    from clitwy.core.registry import registry_dir, write

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    provider = next(p for p in load_catalog(include_user=False).values() if p.backend == backend)
    rows = {provider.id: {"version": "1"}}
    wrong = "navidm" if backend == "opencli" else "opencli"
    write(registry_dir() / f"{wrong}.json", rows)
    assert CatalogService().search(backend=backend, installed=True) == []
    write(registry_dir() / f"{backend}.json", rows)
    assert CatalogService().search(backend=backend, installed=True) == []  # Truncated receipt.


def test_vendor_launcher_info_and_bundle_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hashlib import sha256

    from clitwy.backends.clianything.runtime import launcher, package
    from clitwy.core.registry import registry_dir, write

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    providers = load_catalog(include_user=False)
    bundle = providers["cla:3d-cad"]
    rows = {}
    for member in bundle.install.members:
        provider = providers[member]
        manager, name = package(provider)
        binary = tmp_path / launcher(provider)
        binary.write_bytes(b"fixture")
        rows[member] = {
            "manager": manager,
            "package": name,
            "path": str(binary),
            "digest": sha256(binary.read_bytes()).hexdigest(),
        }
    write(registry_dir() / "clianything.json", rows)
    service = CatalogService(providers)
    assert service.info("apple-photos-mcp")["id"] == "navidm:apple-photos"
    assert service.info("cli-anything-jumpserver")["license"] == providers["cla:jumpserver"].license
    assert service.info(bundle.id)["availability"] == "installed"
    binary.write_bytes(b"changed")
    assert CatalogService(providers).info(bundle.id)["availability"] == "bundled"
