# this_file: src/clitwy/core/jobs.py
"""Job lifecycle shared by synchronous CLI and asynchronous GUI consumers."""

import asyncio
import re
from collections.abc import AsyncIterator, Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from threading import Condition, Event

from clitwy.core.fsutil import atomic, private_dir
from clitwy.core.models import Job, JobEvent
from clitwy.core.paths import home
from clitwy.core.procs import mask, redactions


class JobRegistry:
    """Publish sanitized snapshots and notify waiting consumers."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = private_dir(directory or home() / "state" / "jobs")
        self._changed = Condition()
        self._jobs: dict[str, Job] = {}
        self._signals: dict[str, Event] = {}
        self._secrets: dict[str, list[str]] = {}

    def _publish(self, job: Job) -> None:
        try:
            atomic(self.directory / f"{job.id}.json", job.model_dump_json())
        except OSError:
            # A stopped worker cannot retry publication. End its stream even on disk failure.
            if job.finished is not None:
                self._notify(job)
            raise
        self._notify(job)

    def _notify(self, job: Job) -> None:
        self._jobs[job.id] = job
        if job.finished is not None:
            del self._secrets[job.id]
        self._changed.notify_all()

    def create(self, kind: str, provider_id: str | None = None, *, redact: Iterable[str] = ()) -> Job:
        secrets = redactions(redact)
        if provider_id and mask(provider_id, secrets) != provider_id:
            raise ValueError("Secret in provider ID")
        job = Job(kind=mask(kind, secrets), provider_id=provider_id, state="running", started=datetime.now(UTC))
        with self._changed:
            self._publish(job)
            self._signals[job.id] = Event()
            self._secrets[job.id] = secrets
        return job.model_copy(deep=True)

    def get(self, job_id: str) -> Job:
        with self._changed:
            return self._jobs[job_id].model_copy(deep=True)

    def replay(self, job_id: str) -> Job:
        """Read a saved snapshot without registering a worker or resuming a job."""
        if not re.fullmatch("[0-9a-f]{32}", job_id):
            raise ValueError("Invalid job ID")
        path = self.directory / f"{job_id}.json"
        if path.is_symlink():
            raise ValueError("Invalid job log")
        job = Job.model_validate_json(path.read_bytes())
        if job.id != job_id:
            raise ValueError("Mismatched job ID")
        return job

    def cancellation(self, job_id: str) -> Event:
        """Pass the returned signal to procs.run or check it between work units."""
        with self._changed:
            return self._signals[job_id]

    def cancel(self, job_id: str) -> None:
        with self._changed:
            if self._jobs[job_id].finished is None:
                self._signals[job_id].set()
                self.emit(job_id, JobEvent(kind="result", message="Cancelled", data={"ok": False}))

    def emit(self, job_id: str, event: JobEvent) -> None:
        """A result closes the stream. Use data={"ok": False} to mark failure."""
        with self._changed:
            current = self._jobs[job_id]
            if current.finished is not None:
                raise ValueError("Job already finished")
            secrets = self._secrets[job_id]
            safe = JobEvent(kind=event.kind, message=mask(event.message, secrets), data=mask(event.data, secrets))
            job = current.model_copy(update={"events": [*current.events, safe]})
            if event.kind == "result":
                failed = isinstance(event.data, dict) and event.data.get("ok") is False
                job.state = "failed" if failed else "succeeded"
                if self._signals[job_id].is_set():
                    job.state = "cancelled"
                job.finished = datetime.now(UTC)
            self._publish(job)

    def _wait(self, job_id: str, index: int, timeout: float | None = None) -> Job:
        with self._changed:
            self._changed.wait_for(
                lambda: len(self._jobs[job_id].events) > index or self._jobs[job_id].finished is not None,
                timeout,
            )
            return self._jobs[job_id]

    def events(self, job_id: str) -> Iterator[JobEvent]:
        index = 0
        while True:
            job = self._wait(job_id, index)
            for event in job.events[index:]:
                yield event.model_copy(deep=True)
                index += 1
            if job.finished is not None:
                return

    async def aevents(self, job_id: str) -> AsyncIterator[JobEvent]:
        index = 0
        while True:
            # Release the worker promptly if a subscriber disconnects while idle.
            job = await asyncio.to_thread(self._wait, job_id, index, 0.25)
            for event in job.events[index:]:
                yield event.model_copy(deep=True)
                index += 1
            if job.finished is not None:
                return
