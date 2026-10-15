"""FastAPI entrypoint. Routers are added in L2."""
from fastapi import FastAPI

app = FastAPI(title="AdaptiveAI Lite")


@app.get("/health")
def health() -> dict:
    """Liveness check used by the frontend placeholder."""
    return {"status": "ok"}
