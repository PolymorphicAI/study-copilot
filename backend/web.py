"""Local-only web setup shared by every backend variant."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

HOST = "127.0.0.1"
FRONTEND = Path(__file__).resolve().parent.parent / "study-copilot-full.html"


def setup(app: FastAPI) -> None:
    """Serve the page from the API's own origin and turn away other websites.

    There is deliberately no CORS middleware: the page is same-origin, and
    without CORS headers browsers stop other sites from reading responses.
    """

    @app.middleware("http")
    async def reject_cross_site_writes(request: Request, call_next):
        # Some cross-site POSTs (such as file uploads) are sent without a CORS
        # preflight, so they have to be refused here.
        origin = request.headers.get("origin")
        own_origin = f"{request.url.scheme}://{request.headers.get('host')}"
        if request.method not in ("GET", "HEAD") and origin not in (None, own_origin):
            return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
        return await call_next(request)

    # Checking the Host header blocks DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/app", include_in_schema=False)
    async def frontend():
        return FileResponse(FRONTEND)
