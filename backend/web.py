"""Local-only web setup."""

import mimetypes
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

HOST = "127.0.0.1"
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

# Windows can map these to other types in its registry, which breaks the page.
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("text/javascript", ".js")


def setup(app: FastAPI) -> None:
    """Serve the page from the API's own origin and turn away other websites.

    There is deliberately no CORS middleware: the page is same-origin, and
    without CORS headers browsers stop other sites from reading responses.
    """

    @app.middleware("http")
    async def guard_requests(request: Request, call_next):
        # Some cross-site POSTs (such as file uploads) are sent without a CORS
        # preflight, so they have to be refused here.
        origin = request.headers.get("origin")
        own_origin = f"{request.url.scheme}://{request.headers.get('host')}"
        if request.method not in ("GET", "HEAD") and origin not in (None, own_origin):
            return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith("/app"):
            # Recheck files on every load, so an update never mixes old and new ones.
            response.headers["Cache-Control"] = "no-cache"
        return response

    # Checking the Host header blocks DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    app.mount("/app", StaticFiles(directory=FRONTEND, html=True))
