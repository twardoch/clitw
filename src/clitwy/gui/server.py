# this_file: src/clitwy/gui/server.py
"""Start a private administration session after binding an IPv4 loopback socket."""

import secrets
import socket
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

from clitwy.core.errors import ClitwyError
from clitwy.services.job_service import Jobs

from .catalog import Snapshot
from .routes import agents, catalog, dashboard, jobs, profiles
from .security import LocalAccess

# A connection reset on Windows is never released, so an unbounded shutdown would wait for it forever.
SHUTDOWN_SECONDS = 3


@asynccontextmanager
async def lifespan(app: Starlette) -> AsyncIterator[None]:
    try:
        yield
    finally:
        app.state.jobs.close()


def invalid(request: Request, exc: Exception) -> PlainTextResponse:
    return PlainTextResponse("Operation failed. Check the inputs and configuration.", 400)


def create_app(token: str | None = None) -> Starlette:
    static = StaticFiles(directory=Path(__file__).with_name("static"))
    routes = [*dashboard.routes, *catalog.routes, *profiles.routes, *agents.routes, *jobs.routes]
    app = Starlette(
        routes=[*routes, Mount("/static", app=static, name="static")],
        middleware=[Middleware(LocalAccess)],
        exception_handlers={ValueError: invalid, OSError: invalid, ClitwyError: invalid},
        lifespan=lifespan,
        max_body_size=2 * 1024 * 1024,
    )
    app.state.token = token or secrets.token_urlsafe(32)
    app.state.csrf = secrets.token_urlsafe(32)
    app.state.catalog = Snapshot()
    app.state.jobs = Jobs()
    return app


def serve(port: int, no_browser: bool) -> None:
    app = create_app()
    with socket.create_server(("127.0.0.1", port)) as sock:
        host, port = sock.getsockname()
        url = f"http://{host}:{port}/?token={app.state.token}"
        config = uvicorn.Config(
            app,
            host=host,
            port=port,
            access_log=False,
            proxy_headers=False,
            ws="none",
            timeout_graceful_shutdown=SHUTDOWN_SECONDS,
        )
        print(url, flush=True)
        if not no_browser:
            webbrowser.open(url)
        uvicorn.Server(config).run(sockets=[sock])
