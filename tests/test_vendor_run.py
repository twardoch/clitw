# this_file: tests/test_vendor_run.py
"""Preserve subprocess failures across the backend and public API boundary."""

import os
import sys
from pathlib import Path

import pytest

from clitwy import run
from clitwy.backends import navidm
from clitwy.backends.opencli import runtime
from clitwy.core.models import RunResult


@pytest.mark.parametrize(
    ("provider", "code"),
    [("opencli:hackernews", 24), ("opencli:hackernews", 69), ("navidm:wise", 24), ("navidm:wise", 4)],
)
def test_run_when_vendor_fails_then_preserves_output(
    provider: str, code: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    command = [sys.executable, "-c", f"import sys; print(123); print('failure',file=sys.stderr); sys.exit({code})"]
    monkeypatch.setattr(runtime, "command", lambda: command)
    monkeypatch.setattr(navidm, "_command", lambda *args: command)
    args = ["top"] if provider.startswith("opencli:") else ["tools"]
    result = run(provider, args, allow_write=True, capture=True)
    assert result == RunResult(exit_code=code, stdout=f"123{os.linesep}", stderr=f"failure{os.linesep}", data=123)
    assert capsys.readouterr() == ("", "")
    assert run(provider, args, allow_write=True) == code
    assert capsys.readouterr() == (result.stdout, result.stderr)
