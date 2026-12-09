"""Task routing for every LLM call (FULL_SPEC section 7): `generate(task, messages, schema) -> AgentResult`.

A task profile (`llm_tasks.yaml`) sets the provider order, budget and temperature. `llm.complete_json` stays the
low-level call: per-model cooldowns, per-provider spacing, the one repair attempt on invalid JSON and schema validation.
On top of it the router adds: the global concurrency cap, the `question_verify` rule (never the generator's provider),
mock fixtures per task, a deterministic fallback, and one `agent_runs` row per call. Errors are stored as short codes;
provider messages never reach the UI. A crash inside the call is logged and re-raised (callers already catch it).
"""
import contextlib
import contextvars
import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime, time as dtime, timezone
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config, llm
from app.llm import trace
from app.agents import AgentResult
from app.models import AgentRun

log = logging.getLogger(__name__)
BACKEND = Path(__file__).resolve().parents[2]
TASKS_FILE = BACKEND / "llm_tasks.yaml"
FIXTURES_DIR = BACKEND / "tests" / "fixtures" / "llm"
_last_error: contextvars.ContextVar[str | None] = contextvars.ContextVar("llm_last_error", default=None)
_run_log: contextvars.ContextVar[tuple[Session, int | None] | None] = contextvars.ContextVar("llm_run_log", default=None)


def load_tasks(path: Path = TASKS_FILE) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


_CONF = load_tasks()
_slots = threading.BoundedSemaphore(int(_CONF.get("max_concurrency", 4)))


def profile(task: str) -> dict:
    try:
        return _CONF["tasks"][task]
    except KeyError:
        raise ValueError(f"unknown LLM task: {task}") from None


def messages(system: str, user: str) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def order_providers(providers: list[dict], prefer: list[str], exclude: set[str] = frozenset()) -> list[dict]:
    """Preferred providers first (in `prefer` order), then the rest in their given order; `exclude` removed."""
    named = {p["name"]: p for p in providers}
    ordered = [named[n] for n in prefer if n in named] + [p for p in providers if p["name"] not in prefer]
    return [p for p in ordered if p["name"] not in exclude]


@contextlib.contextmanager
def log_to(db: Session, goal_id: int | None = None):
    """Calls made inside this block add their `agent_runs` row to `db` (committed by the caller's transaction)."""
    token = _run_log.set((db, goal_id))
    try:
        yield
    finally:
        _run_log.reset(token)


def last_error() -> str | None:
    """Short error code of the last `generate` call in this context (None when it succeeded), e.g. `timeout:groq/m`."""
    return _last_error.get()


def load_fixture(task: str) -> Any:
    return json.loads((FIXTURES_DIR / f"{task}.json").read_text(encoding="utf-8"))


def _split(msgs: list[dict]) -> tuple[str, str]:
    system = "\n\n".join(m["content"] for m in msgs if m["role"] == "system")
    user = "\n\n".join(m["content"] for m in msgs if m["role"] != "system")
    return system, user


def _target(db: Session | None, goal_id: int | None) -> tuple[Session | None, int | None]:
    """The session and goal a call logs to: explicit arguments first, then the `log_to` block."""
    ctx = _run_log.get()
    if db is None and ctx is not None:
        db, ctx_goal = ctx
        goal_id = goal_id if goal_id is not None else ctx_goal
    return db, goal_id


def over_goal_budget(db: Session | None, goal_id: int | None) -> bool:
    """True when the goal has used its daily LLM calls (config.GOAL_DAILY_LLM_CALLS; mock and blocked calls don't
    count). Without a session or goal there is nothing to count."""
    if db is None or goal_id is None:
        return False
    since = datetime.combine(datetime.now(timezone.utc).date(), dtime.min, tzinfo=timezone.utc)
    used = db.scalar(select(func.count()).select_from(AgentRun).where(
        AgentRun.goal_id == goal_id, AgentRun.provider != "mock", AgentRun.created_at >= since,
        (AgentRun.error.is_(None)) | (AgentRun.error != "goal_budget")))
    return used >= config.GOAL_DAILY_LLM_CALLS


def _record(db: Session | None, goal_id: int | None, **row) -> None:
    db, goal_id = _target(db, goal_id)
    log.info("agent_run %s", row)
    if db is not None:
        db.add(AgentRun(goal_id=goal_id, **row))


def generate(task: str, msgs: list[dict], schema: type[BaseModel], *, mode: str | None = None,
             providers: list[dict] | None = None, client=None, sleep=time.sleep, clock=time.monotonic,
             budget_s: float | None = None, generator: str | None = None, fallback: Callable[[], Any] | None = None,
             agent: str | None = None, db: Session | None = None, goal_id: int | None = None) -> AgentResult:
    """Run `task`: mock fixture (mock mode) or providers in profile order (live). If nothing valid comes back,
    `fallback()` supplies the data (source 'template'); without a fallback the data is None.
    `generator` = provider that produced the input; required (and never used) for tasks with exclude_generator."""
    prof = profile(task)
    exclude = set()
    if prof.get("exclude_generator"):
        if not generator:
            raise ValueError(f"task {task} needs the generator's provider name")
        exclude = {generator}
    row = {"agent": agent or task, "task": task}
    started = time.monotonic()
    with trace.context(task=task, agent=agent or task, goal_id=_target(db, goal_id)[1]):
        return _generate(task, msgs, schema, prof, row, started, exclude, mode=mode, providers=providers,
                         client=client, sleep=sleep, clock=clock, budget_s=budget_s, fallback=fallback, db=db,
                         goal_id=goal_id)


def _generate(task, msgs, schema, prof, row, started, exclude, *, mode, providers, client, sleep, clock, budget_s,
              fallback, db, goal_id) -> AgentResult:
    if (mode or config.LLM_MODE) != "live":
        data, by, meta = None, "mock", {}
        try:
            data = schema.model_validate(load_fixture(task)).model_dump()
        except (OSError, ValueError, ValidationError) as e:
            meta["error"] = f"bad_fixture:{type(e).__name__}"
        system, user = _split(msgs)
        trace.write("llm_call", outcome="mock" if data is not None else meta["error"], provider="mock",
                    system=system, user=user)
    else:
        ordered = order_providers(llm.load_providers() if providers is None else providers, prof["prefer"], exclude)
        budget = float(prof["budget_s"] if budget_s is None else budget_s)
        meta: dict = {}
        if over_goal_budget(*_target(db, goal_id)):
            data, by, meta["error"] = None, "template", "goal_budget"
            trace.write("llm_call", outcome="goal_budget")
        elif not _slots.acquire(timeout=budget):
            data, by, meta["error"] = None, "template", "busy"
            trace.write("llm_call", outcome="busy")
        else:
            waited = round(time.monotonic() - started, 1)
            try:
                system, user = _split(msgs)
                data, by = llm.complete_json(system, user, schema, providers=ordered, client=client, sleep=sleep,
                                             clock=clock, budget_s=max(budget - waited, 0.0),
                                             temperature=float(prof.get("temperature", 0.4)), meta=meta,
                                             call_s=float(prof["call_s"]) if prof.get("call_s") else None)
            except Exception as e:
                _record(db, goal_id, **row, provider="none", ok=False, fallback_used=True,
                        latency_ms=int((time.monotonic() - started) * 1000), error=f"crash:{type(e).__name__}")
                raise
            finally:
                _slots.release()

    ok = data is not None
    _last_error.set(None if ok else str(meta.get("error") or "all_failed"))
    _record(db, goal_id, **row, provider=by if ok else "none", model=str(meta.get("model") or ""),
            tokens_in=int(meta.get("tokens_in", 0)), tokens_out=int(meta.get("tokens_out", 0)),
            latency_ms=int((time.monotonic() - started) * 1000), ok=ok, fallback_used=not ok,
            error=None if ok else str(meta.get("error") or "all_failed")[:80])
    if not ok:
        return AgentResult(fallback() if fallback else None, "template")
    rationale = data.get("rationale", "") if isinstance(data, dict) else ""
    return AgentResult(data, by, rationale if isinstance(rationale, str) else "")
