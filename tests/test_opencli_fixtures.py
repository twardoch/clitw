# this_file: tests/test_opencli_fixtures.py
"""Replay pinned OpenCLI stdout without Node, a browser or an account."""

import sys
import tomllib
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest

from clitwy.core.errors import ClitwyError
from clitwy.core.procs import run

FIXTURES = Path(__file__).parent / "fixtures" / "opencli"


def replay(name: str, code: int = 0) -> Any:
    script = "import sys; sys.stdout.buffer.write(open(sys.argv[1], 'rb').read()); sys.exit(int(sys.argv[2]))"
    return run([sys.executable, "-c", script, str(FIXTURES / f"{name}.json"), str(code)]).data


def test_opencli_when_offline_then_success_can_contain_failed_checks() -> None:
    pins = tomllib.loads(files("clitwy").joinpath("catalog/pins.toml").read_text(encoding="utf-8"))
    doctor = replay("doctor")
    assert doctor["cliVersion"] == pins["opencli"]["version"] == (FIXTURES / "version.txt").read_text().strip()
    assert doctor["extensionConnected"] is False
    assert doctor["connectivity"]["ok"] is False
    assert {row["status"] for row in replay("auth-status")} == {"unknown", "error"}


def test_opencli_when_listing_then_last_page_omits_next_offset() -> None:
    first, last = replay("list-0"), replay("list-1200")
    assert first["nextOffset"] == len(first["commands"]) == 100
    assert "nextOffset" not in last
    assert last["total"] == first["total"] == 1200 + len(last["commands"])
    assert replay("plugin-list") == []
    assert len(replay("skills-list")) == 4


def test_opencli_when_reading_bare_help_then_preserves_access() -> None:
    assert replay("hackernews-top-help")["access"] == "read"
    assert replay("github-login-help")["access"] == "write"


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("list-catalog-error", "unknown option '--catalog'"),
        ("doctor-format-error", "unknown option '-f'"),
        ("unknown-command", "unknown command 'nosuchcommand'"),
    ],
)
def test_opencli_when_usage_fails_then_reports_stdout_error(name: str, message: str) -> None:
    with pytest.raises(ClitwyError, match=message):
        replay(name, 2)
