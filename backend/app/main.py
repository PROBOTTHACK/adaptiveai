"""FastAPI entrypoint."""
from contextlib import asynccontextmanager

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app import jobs
from app.db import engine, migrate
from app.branch_routes import router as branch_router
from app.monitor_routes import router as monitor_router
from app.node_routes import router as node_router
from app.auth_routes import router as auth_router
from app.routers import router
from app.usage_routes import router as usage_router
from app.intent_routes import router as intent_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    migrate()
    jobs.recover_interrupted(engine)  # one worker: anything still queued/running was cut off
    yield


app = FastAPI(title="AdaptiveAI", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(router)
app.include_router(node_router)
app.include_router(branch_router)
app.include_router(monitor_router)
app.include_router(usage_router)
app.include_router(intent_router)
log = logging.getLogger(__name__)
BUSY = "The server is busy preparing content. Retrying…"


@app.exception_handler(OperationalError)
def db_busy(_request: Request, exc: OperationalError) -> JSONResponse:
    """SQLite still locked after the busy timeout (a long background write): 503, the client retries."""
    if "locked" not in str(exc).lower():
        raise exc
    log.warning("database busy: %s", str(exc.orig)[:120])
    return JSONResponse({"detail": BUSY}, status_code=503, headers={"Retry-After": "2"})


@app.get("/health")
def health() -> dict:
    """Liveness check used by the frontend placeholder."""
    return {"status": "ok"}
