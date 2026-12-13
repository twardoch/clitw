# this_file: src/clitwy/services/job_service.py
"""Run GUI work independently of browser connections and retain launch history."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from clitwy.core.jobs import JobRegistry
from clitwy.core.models import Job, JobEvent

type Worker = Callable[[Event, Callable[[str], None]], None]


class Jobs(JobRegistry):
    def __init__(self) -> None:
        super().__init__()
        self._pool = ThreadPoolExecutor(max_workers=4)
        self.commands: dict[str, str] = {}

    def start(self, kind: str, command: str, worker: Worker, provider_id: str | None = None) -> Job:
        job = self.create(kind, provider_id)
        with self._changed:
            self.commands[job.id] = command
            self._pool.submit(self._run, job.id, worker)
        return job

    def _run(self, job_id: str, worker: Worker) -> None:
        signal = self.cancellation(job_id)

        def log(message: str) -> None:
            if not signal.is_set():
                self.emit(job_id, JobEvent(kind="log", message=message))

        if signal.is_set():
            return
        try:
            worker(signal, log)
            result = JobEvent(kind="result", message="Completed", data={"ok": True})
        except (Exception, SystemExit):  # noqa: BLE001
            # Service exceptions can contain credentials. Never write them to logs.
            result = JobEvent(kind="result", message="Operation failed", data={"ok": False})
        with self._changed:
            if not signal.is_set():
                self.emit(job_id, result)

    def history(self) -> list[Job]:
        with self._changed:
            return [self.get(job_id) for job_id in reversed(self.commands)]

    def close(self) -> None:
        for job in self.history():
            if job.finished is None:
                self.cancel(job.id)
        self._pool.shutdown(cancel_futures=True)
