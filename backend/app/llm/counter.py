"""How many real provider requests this API process made today (LLM and web search), one terminal line each.
In-process only (resets on restart and at midnight UTC); the durable count is `agent_runs`
(`scripts/llm_trace.py --stats`). A line holds no prompt, response or learner data."""
import logging
import threading
from collections import Counter
from datetime import date, datetime, timezone

from app.llm import trace

log = logging.getLogger("app.calls")
_lock = threading.Lock()
_day: date | None = None
_counts: Counter = Counter()


def _today() -> date:
    return datetime.now(timezone.utc).date()


def bump(kind: str, today: date | None = None) -> int:
    """Count one request of `kind` ("llm" or "search"); returns today's number for it."""
    global _day
    today = today or _today()
    with _lock:
        if _day != today:
            _day = today
            _counts.clear()
        _counts[kind] += 1
        return _counts[kind]


def today_counts() -> dict[str, int]:
    with _lock:
        return dict(_counts) if _day == _today() else {}


def note(kind: str, n: int, who: str, outcome: str, seconds: float) -> None:
    """One terminal line, e.g. `LLM call #12 today | lesson_compose | groq/llama | 200 | 3.1s`."""
    ctx = trace._context.get()
    task = ctx.get("task") or "-"
    goal = f" | goal {ctx['goal_id']}" if ctx.get("goal_id") is not None else ""
    label = "LLM call" if kind == "llm" else "Search call"
    log.warning("%s #%d today | %s | %s | %s | %.1fs%s", label, n, task, who, outcome, seconds, goal)
