"""FastAPI entrypoint.

Production pieces (`APP_ENV=production`, see README "Deploy"):
- `/api/...` is the same as `/...` (the built frontend calls `/api` like the Vite dev proxy does).
- With `SERVE_FRONTEND=<dir>` (the Docker image sets it) every non-API GET is answered from the built frontend, with
  `index.html` as the fallback for client-side routes such as `/verify/<id>`.
- Security headers on every response, CORS only for `ALLOWED_ORIGINS`, `/docs` off in production, a JSON 500 that
  never shows internals, `/health` that checks the database.
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import config, jobs, llm
from app.auth_routes import router as auth_router
from app.branch_routes import router as branch_router
from app.db import engine, migrate
from app.intent_routes import router as intent_router
from app.monitor_routes import router as monitor_router
from app.node_routes import router as node_router
from app.routers import router
from app.usage_routes import router as usage_router

log = logging.getLogger(__name__)
BUSY = "The server is busy preparing content. Retrying…"
SERVER_ERROR = "Something went wrong on our side. Try again in a moment."
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # The SPA loads only its own scripts; inline styles come from React style props; fonts from Google Fonts
    # (frontend/index.html); data: images for the inline icon.
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; "
                                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                                "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
                                "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"),
}


def startup_problems() -> list[str]:
    """Setup mistakes worth a loud log line in production (the app still starts)."""
    out = []
    if config.LLM_MODE == "live" and not any(llm.os.getenv(p["key_env"]) for p in llm.load_providers()):
        out.append("LLM_MODE=live but no provider key is set: every AI feature will use its fallback.")
    if not config.COOKIE_SECURE:
        out.append("COOKIE_SECURE is off: session cookies would travel over plain HTTP. Serve over HTTPS and turn it on.")
    if not config.PUBLIC_BASE_URL:
        out.append("PUBLIC_BASE_URL is not set: certificate verify links are relative.")
    if not config.ADMIN_EMAILS:
        out.append("ADMIN_EMAILS is empty: nobody can see the whole app's AI usage.")
    return out


@asynccontextmanager
async def lifespan(_app: FastAPI):
    migrate()
    jobs.recover_interrupted(engine)  # one worker: anything still queued/running was cut off
    if config.PRODUCTION:
        for problem in startup_problems():
            log.warning("setup: %s", problem)
    yield


docs = {} if not config.PRODUCTION else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="AdaptiveAI", lifespan=lifespan, **docs)
for r in (auth_router, router, node_router, branch_router, monitor_router, usage_router, intent_router):
    app.include_router(r)
if config.ALLOWED_ORIGINS:  # same origin needs no CORS; only a frontend on another origin does
    app.add_middleware(CORSMiddleware, allow_origins=sorted(config.ALLOWED_ORIGINS), allow_credentials=True,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    if config.COOKIE_SECURE:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if response.headers.get("content-type", "").startswith(("application/json", "application/pdf")):
        response.headers.setdefault("Cache-Control", "no-store")  # per-learner data: never in a shared cache
    return response


def _frontend_file(path: str) -> Path | None:
    """The built frontend's file for a GET path (index.html for client routes), or None when not serving one."""
    if not config.SERVE_FRONTEND:
        return None
    root = Path(config.SERVE_FRONTEND).resolve()
    candidate = (root / path.lstrip("/")).resolve()
    if candidate.is_file() and candidate.is_relative_to(root):
        return candidate
    index = root / "index.html"
    return index if index.is_file() else None


class ApiPrefix:
    """Pure ASGI wrapper: `/api/x` -> `/x`. When a built frontend is served, other GETs go to it (so `/verify/<id>`
    is the page, `/api/verify/<id>` the JSON)."""

    def __init__(self, inner):
        self.inner = inner

    def __getattr__(self, name):  # app.dependency_overrides, app.routes, ... (tests, tools) reach the FastAPI app
        return getattr(self.inner, name)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope["path"]
            if path == "/api" or path.startswith("/api/"):
                stripped = path[4:] or "/"
                scope = {**scope, "path": stripped, "raw_path": stripped.encode()}
            elif config.SERVE_FRONTEND and scope["method"] in ("GET", "HEAD") and path != "/health":
                file = _frontend_file(path)
                if file is not None:
                    cache = "no-cache" if file.name == "index.html" else "public, max-age=31536000, immutable"
                    headers = {**SECURITY_HEADERS, "Cache-Control": cache}
                    return await FileResponse(file, headers=headers)(scope, receive, send)
        await self.inner(scope, receive, send)


@app.exception_handler(OperationalError)
def db_busy(_request: Request, exc: OperationalError) -> JSONResponse:
    """SQLite still locked after the busy timeout (a long background write): 503, the client retries."""
    if "locked" not in str(exc).lower():
        log.exception("database error", exc_info=exc)
        return JSONResponse({"detail": SERVER_ERROR}, status_code=500)
    log.warning("database busy: %s", str(exc.orig)[:120])
    return JSONResponse({"detail": BUSY}, status_code=503, headers={"Retry-After": "2"})


@app.exception_handler(Exception)
def server_error(_request: Request, exc: Exception) -> JSONResponse:
    """Never show a traceback or an internal message; the log has the details."""
    log.exception("unhandled error", exc_info=exc)
    return JSONResponse({"detail": SERVER_ERROR}, status_code=500)


@app.get("/health")
def health() -> JSONResponse:
    """Liveness + database check (Docker healthcheck, load balancers)."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any failure means unhealthy
        log.exception("health check: database unreachable")
        return JSONResponse({"status": "error", "database": "unreachable"}, status_code=503)
    return JSONResponse({"status": "ok"})


fastapi_app = app
app = ApiPrefix(fastapi_app)  # what uvicorn serves (`app.main:app`)
