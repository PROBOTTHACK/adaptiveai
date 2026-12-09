"""FastAPI entrypoint."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import migrate
from app.routers import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    migrate()
    yield


app = FastAPI(title="AdaptiveAI", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health() -> dict:
    """Liveness check used by the frontend placeholder."""
    return {"status": "ok"}
