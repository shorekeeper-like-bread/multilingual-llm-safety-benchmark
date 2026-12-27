"""Máy chủ web chạy cục bộ: chỉ nhận yêu cầu từ chính máy này."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from .api import models, reports, runs, suites, targets
from .config import DB_PATH, WEB_DIR
from .core.suites import ensure_builtin
from .db import Database
from .state import Services

_LOCAL = {"127.0.0.1", "localhost", "::1"}
_CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
        "connect-src 'self' ws://127.0.0.1:* ws://localhost:*; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")


class LocalOnly:
    """Chặn trang web lạ mượn trình duyệt của người dùng để gọi vào công cụ (kể cả WebSocket)."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        host = headers.get("host", "")
        origin = headers.get("origin")
        allowed = (urlsplit(f"//{host}").hostname or "") in _LOCAL
        if origin is not None:
            allowed = allowed and urlsplit(origin).netloc == host
        if allowed:
            await self.app(scope, receive, send)
        elif scope["type"] == "websocket":
            await receive()
            await send({"type": "websocket.close", "code": 1008})
        else:
            response = JSONResponse({"detail": {"message": "Chỉ dùng được từ chính máy này."}}, 403)
            await response(scope, receive, send)


def create_app(db: Database | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = db or Database(DB_PATH)
        database.recover_interrupted()
        ensure_builtin(database)
        app.state.services = Services.build(database)
        yield
        await app.state.services.close()

    app = FastAPI(title="Kiểm định An toàn LLM Đa ngôn ngữ", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(LocalOnly)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", _CSP)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(str(p) for p in e["loc"] if p != "body") for e in error.errors()})
        return JSONResponse({"detail": {"message": f"Dữ liệu gửi lên chưa hợp lệ ở: {', '.join(fields)}."}}, 422)

    for module in (targets, runs, suites, models, reports):
        app.include_router(module.router)

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    app.mount("/", StaticFiles(directory=WEB_DIR), name="web")
    return app


app = create_app()
