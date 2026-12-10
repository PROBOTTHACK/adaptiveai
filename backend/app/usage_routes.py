"""AI usage dashboard (M9a): calls, failures, fallbacks, latency and tokens per task and provider, from `agent_runs`
plus provider requests from the LLM trace. Read-only; only the caller's own goals."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.engine import usage
from app.llm import counter, router as llm_router, trace
from app.models import AgentRun, Goal, User
from app.routers import current_user

router = APIRouter()
COLUMNS = ("created_at", "task", "provider", "model", "ok", "fallback_used", "latency_ms", "tokens_in", "tokens_out",
           "error", "goal_id")


def since(days: int) -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)


def load_runs(db: Session, after: datetime, goal_ids: list[int] | None = None) -> list[dict]:
    """agent_runs rows as dicts (newer than `after`; only `goal_ids` when given)."""
    q = select(AgentRun).where(AgentRun.created_at >= after)
    if goal_ids is not None:
        q = q.where(AgentRun.goal_id.in_(goal_ids))
    return [{c: getattr(r, c) for c in COLUMNS} for r in db.scalars(q)]


def budgets(tasks) -> dict[str, float]:
    out = {}
    for t in set(tasks):
        try:
            out[t] = float(llm_router.profile(t).get("budget_s") or 0) or None
        except (KeyError, ValueError):
            out[t] = None
    return out


def trace_rows(after: datetime, goal_ids: list[int]) -> list[dict]:
    cutoff = after.replace(tzinfo=timezone.utc).isoformat()
    ids = set(goal_ids)
    return [r for r in trace.read() if r.get("at", "") >= cutoff and r.get("goal_id") in ids]


@router.get("/usage")
def get_usage(days: int = 7, goal: int | None = None, user: User = Depends(current_user),
              db: Session = Depends(get_db)) -> dict:
    days = max(1, min(days, 90))
    mine = list(db.scalars(select(Goal.id).where(Goal.user_id == user.id)))
    if goal is not None:
        if goal not in mine:
            raise HTTPException(404, "goal not found")
        mine = [goal]
    after = since(days)
    runs = load_runs(db, after, mine)
    out = usage.summarize(runs, budgets(r["task"] for r in runs))
    return {**out, "days": days, "goal": goal, "slots": usage.slots(trace_rows(after, mine)),
            "today": counter.today_counts()}
