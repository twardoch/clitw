# this_file: src/clitwy/gui/routes/jobs.py
"""Per-launch history and resumable event streams."""

import json
from collections.abc import AsyncIterator

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response, StreamingResponse
from starlette.routing import Route

from clitwy.core.models import Job
from clitwy.gui.views import render


def selected(request: Request) -> Job:
    try:
        return request.app.state.jobs.get(request.path_params["job_id"])
    except KeyError:
        raise HTTPException(404) from None


def history(request: Request) -> Response:
    jobs = request.app.state.jobs
    job = selected(request) if "job_id" in request.path_params else None
    hint = jobs.commands.get(job.id) if job else None
    return render(request, "jobs.html", "jobs", jobs=jobs.history(), job=job, command=hint)


def cancel(request: Request) -> Response:
    job = selected(request)
    request.app.state.jobs.cancel(job.id)
    return RedirectResponse(f"/jobs/{job.id}", 303)


async def events(request: Request) -> Response:
    job = selected(request)
    jobs = request.app.state.jobs
    after = int(request.headers.get("last-event-id", "0"))
    if not 0 <= after <= len(job.events):
        raise HTTPException(400)
    if job.finished and after == len(job.events):
        return Response(status_code=204)

    async def stream() -> AsyncIterator[str]:
        index = 0
        async for event in jobs.aevents(job.id):
            index += 1
            if index <= after:
                continue
            data = event.model_dump()
            if event.kind == "result":
                data["state"] = jobs.get(job.id).state
            yield f"id: {index}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


routes = [
    Route("/jobs", history),
    Route("/jobs/{job_id}", history),
    Route("/jobs/{job_id}/events", events),
    Route("/jobs/{job_id}/cancel", cancel, methods=["POST"]),
]
