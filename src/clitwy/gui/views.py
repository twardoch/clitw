# this_file: src/clitwy/gui/views.py
"""Page context and secret-free CLI equivalents for GUI actions."""

import shlex
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.templating import Jinja2Templates

from clitwy.services.job_service import Worker

templates = Jinja2Templates(directory=Path(__file__).with_name("templates"))


def command(*args: str) -> str:
    return shlex.join(["clitwy", *args])


def hint_response(response: Response, hint: str | None) -> Response:
    if hint and hint.isascii() and hint.isprintable():
        response.headers["X-Clitwy-Command"] = hint
    return response


def render(request: Request, template: str, active: str, *, status_code: int = 200, **context: Any) -> Response:
    context.update(csrf=request.app.state.csrf, active=active)
    response = templates.TemplateResponse(request, template, context, status_code=status_code)
    return hint_response(response, context.get("command"))


def start_job(request: Request, kind: str, command: str, worker: Worker, provider_id: str | None = None) -> Response:
    job = request.app.state.jobs.start(kind, command, worker, provider_id)
    return hint_response(RedirectResponse(f"/jobs/{job.id}", 303), command)
