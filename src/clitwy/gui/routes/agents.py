# this_file: src/clitwy/gui/routes/agents.py
"""Agent and skill forms share the CLI's configuration and ownership checks."""

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from clitwy.gui import exposures
from clitwy.gui.views import command, render


def _agents(request: Request, data: dict[str, str]) -> Response:
    context = {"diff": None, "selection": {}}
    if action := request.path_params.get("action"):
        state, args = exposures.exposure(action, data)
        context.update(state, command=command(*args))
    matrix = exposures.matrix(data.get("scope", "user"), data.get("provider") or "mcp:octen")
    return render(request, "agents.html", "agents", **matrix, **context)


def _skills(request: Request, data: dict[str, str]) -> Response:
    action = request.path_params.get("action")
    args = exposures.change_skill(action, data) if action else None
    context = exposures.skill_page(data.get("provider", ""), preview=not action)
    return render(request, "skills.html", "skills", **context, command=command(*args) if args else None)


async def page(request: Request) -> Response:
    handler = _agents if request.url.path.startswith("/agents") else _skills
    if request.method == "POST":
        async with request.form() as form:
            data = {k: v for k, v in form.items() if isinstance(v, str)}
    else:
        data = dict(request.query_params)
    return await run_in_threadpool(handler, request, data)


routes = [
    Route("/agents", page),
    Route("/skills", page),
    Route("/agents/{action}", page, methods=["POST"]),
    Route("/skills/{action}", page, methods=["POST"]),
]
