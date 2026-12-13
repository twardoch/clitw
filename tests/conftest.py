# this_file: tests/conftest.py
"""Protect the developer's 3.x state from tests that select a 2.x home."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolate_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLITWY_HOME", raising=False)


@pytest.fixture(autouse=True)
def isolate_bin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path / "test-bin"))
