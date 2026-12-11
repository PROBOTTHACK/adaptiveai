"""AI usage dashboard (M9a): every provider request per model, per provider and in total (`llm_requests`), plus calls
per task (`agent_runs`). Read-only. Scope "mine" = the caller's goals; "all" = the whole app, including calls with no
goal (MERN-track lessons, shared role packs): name-only login, so nothing here is private to another learner."""
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app import llm
from app.db import get_db
from app.engine import usage
from app.llm import caps, counter, router as llm_router
from app.models import AgentRun, Goal, LlmRequest, User
from app import auth
from app.routers import current_user

router = APIRouter()
RUN_COLUMNS = ("created_at", "task", "provider", "model", "ok", "fallback_used", "latency_ms", "tokens_in", "tokens_out",
               "error", "goal_id")
REQUEST_COLUMNS = ("created_at", "provider", "model", "task", "goal_id", "attempt", "status", "outcome", "latency_ms",
                   "tokens_in", "tokens_out")


def since(days: int) -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)


def load_runs(db: Session, after: datetime, goal_ids: list[int] | None = None) -> list[dict]:
    """agent_runs rows as dicts (newer than `after`; only `goal_ids` when given)."""
    q = select(AgentRun).where(AgentRun.created_at >= after)
    if goal_ids is not None:
        q = q.where(AgentRun.goal_id.in_(goal_ids))
    return [{c: getattr(r, c) for c in RUN_COLUMNS} for r in db.scalars(q)]


def load_requests(db: Session, after: datetime, goal_ids: list[int] | None = None) -> list[dict]:
    """llm_requests rows as dicts (newer than `after`; only `goal_ids` when given, else every request)."""
    q = select(LlmRequest).where(LlmRequest.created_at >= after)
    if goal_ids is not None:
        q = q.where(LlmRequest.goal_id.in_(goal_ids))
    return [{c: getattr(r, c) for c in REQUEST_COLUMNS} for r in db.scalars(q)]


def _safe(load, *args) -> list[dict] | None:
    """Rows, or None when the table does not exist yet (the API has not migrated this database: restart it). Runs in
    a savepoint: on Postgres a failed statement would otherwise abort the rest of the request's transaction."""
    db = args[0]
    try:
        with db.begin_nested():
            return load(*args)
    except (OperationalError, ProgrammingError) as exc:
        if not any(s in str(exc).lower() for s in ("no such table", "does not exist")):
            raise
        return None


def budgets(tasks) -> dict[str, float]:
    out = {}
    for t in set(tasks):
        try:
            out[t] = float(llm_router.profile(t).get("budget_s") or 0) or None
        except (KeyError, ValueError):
            out[t] = None
    return out


@router.get("/usage")
def get_usage(days: int = 7, goal: int | None = None, scope: str = "mine", user: User = Depends(current_user),
              db: Session = Depends(get_db)) -> dict:
    days = max(1, min(days, 90))
    if scope not in ("mine", "all"):
        raise HTTPException(422, "scope must be mine or all")
    if scope == "all" and goal is None and not auth.is_admin(user):
        raise HTTPException(403, "Only admins (ADMIN_EMAILS) can see the whole app's AI usage.")
    ids: list[int] | None = list(db.scalars(select(Goal.id).where(Goal.user_id == user.id)))
    if goal is not None:
        if goal not in ids:
            raise HTTPException(404, "goal not found")
        ids = [goal]
    elif scope == "all":
        ids = None
    after = since(days)
    runs = _safe(load_runs, db, after, ids) or []
    rows = _safe(load_requests, db, after, ids)
    tasks = usage.summarize(runs, budgets(r["task"] for r in runs))
    limits = caps.status([p for p in llm.load_providers() if os.getenv(p["key_env"])])
    requests = usage.requests_summary(rows or [], limits)
    return {"days": days, "goal": goal, "scope": "goal" if goal is not None else scope, "today": counter.today_counts(),
            "recording": rows is not None, "requests": requests, "limits": limits, "tasks": tasks}
