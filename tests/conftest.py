# this_file: tests/conftest.py
"""Protect the developer's 3.x state from tests that select a 2.x home."""

import os
from pathlib import Path

import pytest

# Typer forces terminal styling under GitHub Actions and reads this once, on import.
os.environ["_TYPER_FORCE_DISABLE_TERMINAL"] = "1"


@pytest.fixture(autouse=True)
def isolate_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLITWY_HOME", raising=False)


@pytest.fixture(autouse=True)
def isolate_bin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path / "test-bin"))
