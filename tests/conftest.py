# this_file: tests/conftest.py
"""Protect the developer's 3.x state from tests that select a 2.x home."""

import pytest


@pytest.fixture(autouse=True)
def isolate_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLITWY_HOME", raising=False)
