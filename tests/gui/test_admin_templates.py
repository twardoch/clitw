# this_file: tests/gui/test_admin_templates.py
"""Guard the admin templates against leaking values or interpreting upstream HTML."""

import pytest

from clitwy.core.catalog import load_catalog

pytestmark = pytest.mark.gui
pytest.importorskip("starlette")
jinja = pytest.importorskip("jinja2")


@pytest.fixture
def templates() -> jinja.Environment:
    from clitwy.gui.views import templates

    return templates.env


@pytest.mark.parametrize("page", ["profiles", "provider"])
def test_env_when_value_supplied_then_only_name_and_mask_render(templates: jinja.Environment, page: str) -> None:
    html = templates.get_template(f"{page}.html").render(
        provider=load_catalog()["mcp:octen"], env={"API_KEY": "private-literal"}, csrf="example"
    )
    assert "private-literal" not in html
    assert "API_KEY" in html and "****" in html
    assert 'type="password"' in html


@pytest.mark.parametrize(("page", "field"), [("agents", "diff"), ("skills", "markdown"), ("provider", "manual")])
def test_preview_when_content_contains_markup_then_escaped(templates: jinja.Environment, page: str, field: str) -> None:
    html = templates.get_template(f"{page}.html").render(
        provider=load_catalog()["mcp:octen"],
        provider_id="mcp:octen",
        selection={"digest": "example"},
        **{field: "<script>"},
    )
    assert "&lt;script&gt;" in html and "<script>" not in html
    if page == "agents":
        assert "<dialog open data-preview" in html
        assert 'action="/agents/apply"' in html
        assert 'name="digest" value="example"' in html


@pytest.mark.parametrize("page", ["agents", "provider"])
def test_unavailable_agent_when_rendered_then_warns_and_omits_actions(templates: jinja.Environment, page: str) -> None:
    html = templates.get_template(f"{page}.html").render(
        provider=load_catalog()["mcp:octen"],
        provider_id="mcp:octen",
        agents=[{"agent": "codex", "backup": True}],
        supports_mcp=True,
        unavailable_agents=["codex"],
    )
    assert "Configuration unavailable for codex" in html
    assert "No agent access configured" not in html
    assert "/agents/preview" not in html and "/agents/restore" not in html


def test_installed_bundle_when_rendered_then_links_to_individual_uninstalls(templates: jinja.Environment) -> None:
    bundle = load_catalog()["cla:3d-cad"]
    html = templates.get_template("provider.html").render(provider=bundle, installed=True)
    assert "/uninstall" not in html
    for member in bundle.install.members:
        assert f'href="/providers/{member}"' in html
