"""Durable log of every provider HTTP request (`llm_requests`): each model on its own, fallbacks and repairs included,
so the AI usage page and `scripts/llm_trace.py --stats` can count per model and in total. Written in its own short
session (never the caller's transaction) and never raises. Holds no prompt, response or learner data.
Tests replace `SINK` with a list collector (conftest), so they never write to the dev database."""
import logging
from collections.abc import Callable

from app.llm import trace

log = logging.getLogger(__name__)
FIELDS = ("provider", "model", "attempt", "status", "outcome", "latency_ms", "tokens_in", "tokens_out")


def _write_db(row: dict) -> None:
    from app.db import SessionLocal
    from app.models import LlmRequest

    with SessionLocal() as s:
        s.add(LlmRequest(**row))
        s.commit()


SINK: Callable[[dict], None] = _write_db


def build_row(**fields) -> dict:
    """The row for one request: the given fields + task/agent/goal_id from the trace context."""
    ctx = trace._context.get()
    row = {k: fields.get(k) for k in FIELDS}
    row["model"] = (row["model"] or "")[:120]
    row["attempt"] = row["attempt"] or "first"
    row["latency_ms"] = int(row["latency_ms"] or 0)
    row["tokens_in"], row["tokens_out"] = int(row["tokens_in"] or 0), int(row["tokens_out"] or 0)
    row.update(task=str(ctx.get("task") or "")[:40], agent=str(ctx.get("agent") or "")[:40],
               goal_id=ctx.get("goal_id") if isinstance(ctx.get("goal_id"), int) else None)
    return row


def record(**fields) -> None:
    """Store one request. A failed write only logs: tracking must never break a call."""
    try:
        SINK(build_row(**fields))
    except Exception:  # noqa: BLE001
        log.warning("could not record the LLM request", exc_info=True)
