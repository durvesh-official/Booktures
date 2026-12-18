"""Single-process, same-origin deployment with an operator-only access gate."""
import base64
import binascii
import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from starlette.responses import JSONResponse
from starlette.staticfiles import StaticFiles

from src.api import create_app


def build_app(
    storage_root: str | Path,
    frontend_dir: str | Path,
    password: str,
    origin: str,
    max_pages: int = 30,
) -> FastAPI:
    """Serve a private, single-operator reader and API under one origin."""
    if len(password) < 20:
        raise ValueError("Set a deployment password of at least 20 characters")
    parsed = urlsplit(origin)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Set BOOKTURES_ORIGIN to the exact external origin without a trailing slash")
    frontend_dir = Path(frontend_dir)
    api = create_app(storage_root, max_upload_pages=max_pages)
    # The mounted application must share its lifespan with the outer application.
    @asynccontextmanager
    async def lifespan(_app):
        async with api.router.lifespan_context(api):
            yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/api", api)
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
    expected = ("booktures:" + password).encode("utf-8")

    @app.middleware("http")
    async def operator_gate(request: Request, call_next):
        if request.url.path == "/health" and request.method == "GET":
            return JSONResponse({"status": "ok"})
        authorization = request.headers.get("authorization", "")
        scheme, _, encoded = authorization.partition(" ")
        try:
            supplied = base64.b64decode(encoded, validate=True) if scheme.lower() == "basic" else b""
        except (ValueError, binascii.Error):
            supplied = b""
        if not hmac.compare_digest(expected, supplied):
            return JSONResponse({"detail": "Operator access required"}, status_code=401,
                                headers={"WWW-Authenticate": 'Basic realm="Booktures", charset="UTF-8"'})
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            supplied_origin = request.headers.get("origin")
            if (supplied_origin and supplied_origin != origin) or request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Cross-origin request rejected"}, status_code=403)
            if request.url.path.rstrip("/") == "/api/books/upload" and "content-length" not in request.headers:
                return JSONResponse({"detail": "Content-Length required"}, status_code=411)
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    return app


def production_app() -> FastAPI:
    """Construct the production app from deployment environment settings."""
    return build_app(
        os.environ.get("BOOKTURES_STORAGE_ROOT", "/data/books"),
        os.environ.get("BOOKTURES_FRONTEND_DIR", "frontend/dist"),
        os.environ.get("BOOKTURES_PASSWORD", ""),
        os.environ.get("BOOKTURES_ORIGIN", ""),
        int(os.environ.get("BOOKTURES_MAX_PAGES", "30")),
    )
