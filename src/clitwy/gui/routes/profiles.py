# this_file: src/clitwy/gui/routes/profiles.py
"""Profile, environment, keyring and browser sign-in forms."""

from keyring.errors import KeyringError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from clitwy.backends import resolve
from clitwy.gui import identity
from clitwy.gui.views import command, hint_response, render, start_job
from clitwy.secrets.profiles import get_profile


def _page(request: Request, data: dict[str, str], upload: bytes | None = None) -> Response:
    provider = data.get("provider", "")
    profile = data.get("profile", "")
    action = request.path_params.get("action")
    group = request.url.path.split("/")[1]
    args = []
    revealed = None
    if group == "profiles" and action:
        profile, args = identity.change_profile(action, data)
    elif group == "secrets":
        revealed, args = identity.change_secret(action, data)
    elif group == "env":
        args, download = identity.environment(action, data, upload)
        if download is not None:
            response = Response(
                download,
                media_type="application/octet-stream",
                headers={"Content-Disposition": 'attachment; filename=".env"'},
            )
            return hint_response(response, command(*args))
    elif group == "auth":
        target = resolve(provider)
        if action not in identity.auth_actions(target):
            raise ValueError("Unsupported authentication action")
        selected = get_profile(target.id, profile or None)
        args = ["auth", action, target.id, "--profile", selected.name]
        if action != "status":
            return start_job(request, action, command(*args), identity.auth_worker(args), provider_id=target.id)
    return render(
        request,
        "profiles.html",
        "profiles",
        **identity.context(provider, profile, probe=group == "auth"),
        revealed=revealed,
        command=command(*args) if args else None,
    )


async def page(request: Request) -> Response:
    try:
        if request.method == "GET":
            return await run_in_threadpool(_page, request, dict(request.query_params))
        async with request.form() as form:
            data = {k: v for k, v in form.items() if isinstance(v, str)}
            file = form.get("file")
            return await run_in_threadpool(
                _page, request, data, await file.read() if isinstance(file, UploadFile) else None
            )
    except KeyringError:
        raise ValueError("Credential store unavailable") from None


routes = [
    Route("/profiles", page),
    *[Route(f"/{group}/{{action}}", page, methods=["POST"]) for group in ("profiles", "secrets", "env", "auth")],
]
