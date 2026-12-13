# this_file: src/clitwy/gui/security.py
"""Protect the loopback listener, including static files and event streams."""

from secrets import compare_digest

from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response


def matches(value: object, expected: str) -> bool:
    return isinstance(value, str) and compare_digest(value.encode(), expected.encode())


async def valid_csrf(request: Request) -> bool:
    supplied = request.headers.get("x-csrf-token")
    if supplied is None:
        # Cache the bytes for downstream handlers before the form parser consumes them.
        await request.body()
        async with request.form() as fields:
            supplied = fields.get("csrf")
    return matches(supplied, request.app.state.csrf)


class LocalAccess(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            response = await self.authorize(request, call_next)
        except (HTTPException, ValueError):
            response = PlainTextResponse("Invalid request", 400)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer" if "token" in request.query_params else "same-origin",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": (
                    "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
                    "base-uri 'none'; form-action 'self'; object-src 'none'"
                ),
            }
        )
        return response

    async def authorize(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        port = request.scope["server"][1] or 80
        host = "127.0.0.1" if port == 80 else f"127.0.0.1:{port}"
        denied = PlainTextResponse("Forbidden", 403)
        if request.headers.getlist("host") != [host] or request.headers.getlist("origin") not in (
            [],
            [f"http://{host}"],
        ):
            return denied
        token = request.app.state.token
        cookie = f"clitwy_{port}"
        if request.method == "GET" and request.url.path == "/" and "token" in request.query_params:
            if not matches(request.query_params["token"], token):
                return denied
            response = RedirectResponse("/", 303)
            response.set_cookie(cookie, token, httponly=True, samesite="strict")
            return response
        if not matches(request.cookies.get(cookie), token):
            return denied
        if request.method not in {"GET", "HEAD"} and not await valid_csrf(request):
            return denied
        return await call_next(request)
