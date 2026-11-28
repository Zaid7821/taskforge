"""FastAPI application factory."""

import asyncio
import contextlib
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.deps import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER, REFRESH_COOKIE
from app.api.v1 import router as v1_router
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, log
from app.core.security import constant_time_equals
from app.realtime.hub import hub

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
API_CSP = "default-src 'none'; frame-ancestors 'none'"


def _error(status: int, code: str, message: str, details=None, request_id: str | None = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details, "request_id": request_id}}
    return JSONResponse(status_code=status, content=body)


@asynccontextmanager
async def lifespan(app: FastAPI):
    hub.attach_loop()
    listener = asyncio.create_task(hub.run_redis_listener())
    yield
    listener.cancel()
    with contextlib.suppress(asyncio.CancelledError, Exception):
        await listener


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    docs = settings.expose_docs or settings.environment != "production"
    app = FastAPI(
        title=f"{settings.app_name} API",
        version="1.0.0",
        description="Multi-tenant project management API. Cookie auth requires the X-CSRF-Token header "
        "on unsafe methods; bearer tokens do not.",
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Authorization", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        if len(request_id) > 64:
            request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id, method=request.method, path=request.url.path)

        # CSRF: cookie-authenticated unsafe requests must echo the CSRF cookie in a header.
        uses_cookie_auth = (
            ACCESS_COOKIE in request.cookies or REFRESH_COOKIE in request.cookies
        ) and not request.headers.get("authorization")
        if request.method in UNSAFE_METHODS and uses_cookie_auth:
            if not constant_time_equals(request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER)):
                log.warning("csrf_rejected")
                return _error(403, "csrf_failed", "Missing or invalid CSRF token", request_id=request_id)

        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if not request.url.path.startswith("/api/docs"):
            response.headers.setdefault("Content-Security-Policy", API_CSP)
        response.headers["X-Request-ID"] = request_id
        if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
        log.info(
            "request",
            status=response.status_code,
            duration_ms=elapsed_ms,
            user_id=getattr(request.state, "user_id", None),
        )
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return _error(exc.status_code, exc.code, exc.message, exc.details, getattr(request.state, "request_id", None))

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        details = [
            {"loc": [str(p) for p in e.get("loc", [])], "msg": e.get("msg"), "type": e.get("type")}
            for e in exc.errors()
        ]
        return _error(
            422, "validation_failed", "Request validation failed", details, getattr(request.state, "request_id", None)
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException):
        return _error(exc.status_code, "http_error", str(exc.detail), None, getattr(request.state, "request_id", None))

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled_error")
        return _error(500, "internal_error", "Something went wrong", None, getattr(request.state, "request_id", None))

    @app.get("/api/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    app.include_router(v1_router, prefix="/api/v1")
    return app


app = create_app()
