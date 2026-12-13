# this_file: tests/test_jobs.py
"""Registry consumers see ordered, sanitized events, even after reconnecting."""

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from clitwy.core.jobs import JobRegistry
from clitwy.core.models import JobEvent


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_job_event_when_nonfinite_then_rejected_before_replay(value):
    with pytest.raises(ValidationError, match="finite"):
        JobEvent(kind="result", data={"nested": [value]})


def test_events_when_concurrent_then_isolated_and_replayable(tmp_path):
    registry = JobRegistry(tmp_path)

    def publish(i):
        job = registry.create("install", f"local:provider{i}", redact=["private"])
        registry.emit(job.id, JobEvent(kind="log", message=f"{i} private", data=[{"private": "private"}]))
        registry.emit(job.id, JobEvent(kind="result", data={"ok": i % 2 == 0}))
        return job.id

    with ThreadPoolExecutor() as pool:
        ids = list(pool.map(publish, range(6)))
    for i, job_id in enumerate(ids):
        saved = JobRegistry(tmp_path).replay(job_id)
        assert saved == registry.get(job_id)
        assert saved.state == ("failed" if i % 2 else "succeeded")
        assert saved.started <= saved.finished
        assert saved.events == list(registry.events(job_id))
        assert saved.events[0].message.startswith(str(i))
        assert "private" not in saved.model_dump_json()
    for path in tmp_path.iterdir():
        assert "private" not in path.read_text()
        if os.name == "posix":
            assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError):
        registry.replay("../other")


def test_aevents_when_live_then_both_consumers_wake_on_cancel(tmp_path):
    registry = JobRegistry(tmp_path)
    job = registry.create("login")
    signal = registry.cancellation(job.id)

    async def consume():
        stream = registry.aevents(job.id)
        first = asyncio.create_task(anext(stream))
        await asyncio.sleep(0.01)
        assert not first.done()
        registry.emit(job.id, JobEvent(kind="prompt", message="login"))
        assert (await first).kind == "prompt"
        registry.cancel(job.id)
        registry.cancel(job.id)
        assert [event.kind async for event in stream] == ["result"]

    with ThreadPoolExecutor() as pool:
        reader = pool.submit(list, registry.events(job.id))
        try:
            asyncio.run(asyncio.wait_for(consume(), timeout=3))
        finally:
            registry.cancel(job.id)
        assert reader.result(timeout=1) == registry.replay(job.id).events
    assert signal.is_set() and registry.get(job.id).state == "cancelled"
    with pytest.raises(ValueError):
        registry.emit(job.id, JobEvent(kind="result"))


def test_emit_when_persistence_fails_then_does_not_publish(tmp_path, monkeypatch):
    registry = JobRegistry(tmp_path)
    job = registry.create("install")

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr("clitwy.core.jobs.atomic", fail)
    with pytest.raises(OSError):
        registry.emit(job.id, JobEvent(kind="log", message="invisible"))
    assert registry.get(job.id).events == []
    with pytest.raises(KeyError):
        registry.get("unknown")


def test_cancel_when_write_fails_then_signal_and_wake_readers(tmp_path, monkeypatch):
    registry = JobRegistry(tmp_path)
    job = registry.create("install")
    signal = registry.cancellation(job.id)

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr("clitwy.core.jobs.atomic", fail)
    with pytest.raises(OSError):
        registry.cancel(job.id)
    assert signal.is_set() and registry.get(job.id).state == "cancelled"
    assert list(registry.events(job.id))[-1].kind == "result"


def test_create_when_provider_includes_secret_then_refuses_to_persist(tmp_path):
    registry = JobRegistry(tmp_path)
    with pytest.raises(ValueError):
        registry.create("login", "local:private", redact=["private"])
    assert not list(tmp_path.iterdir())
