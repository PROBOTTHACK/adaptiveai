"""FastAPI entrypoint."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import jobs
from app.db import engine, migrate
from app.branch_routes import router as branch_router
from app.monitor_routes import router as monitor_router
from app.node_routes import router as node_router
from app.routers import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    migrate()
    jobs.recover_interrupted(engine)  # one worker: anything still queued/running was cut off
    yield


app = FastAPI(title="AdaptiveAI", lifespan=lifespan)
app.include_router(router)
app.include_router(node_router)
app.include_router(branch_router)
app.include_router(monitor_router)


@app.get("/health")
def health() -> dict:
    """Liveness check used by the frontend placeholder."""
    return {"status": "ok"}
