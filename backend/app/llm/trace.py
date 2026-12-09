"""LLM trace: one JSON line per provider request (and per build stage) in `config.LLM_TRACE_FILE`, so a developer can
see where a build stopped and exactly what the pipeline sent and got back. Local file only (gitignored), on by default
(`LLM_TRACE=0` turns it off). Never holds headers or API keys; prompts never carry the learner's name or id.
`scripts/llm_trace.py` prints it readably."""
import contextlib
import contextvars
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

from app import config

log = logging.getLogger(__name__)
RESPONSE_CHARS = 4000
_lock = threading.Lock()
_context: contextvars.ContextVar[dict] = contextvars.ContextVar("llm_trace", default={})


@contextlib.contextmanager
def context(**fields):
    """Fields (task, agent, goal_id, job_id...) added to every line written inside the block."""
    token = _context.set({**_context.get(), **{k: v for k, v in fields.items() if v is not None}})
    try:
        yield
    finally:
        _context.reset(token)


def enabled() -> bool:
    return config.LLM_TRACE


def write(event: str, **fields) -> None:
    """Append one line. Never raises: tracing must not break a request or a build."""
    if not enabled():
        return
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "event": event, **_context.get(),
           **fields}
    if isinstance(row.get("response"), str):
        row["response"] = row["response"][:RESPONSE_CHARS]
    try:
        path = Path(config.LLM_TRACE_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(row, ensure_ascii=False, default=str)
        with _lock, path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:  # noqa: BLE001 - a full disk or bad path only loses the trace
        log.warning("could not write the LLM trace", exc_info=True)


def read(path: Path | str | None = None) -> list[dict]:
    """All lines of the trace file (broken lines skipped)."""
    path = Path(path or config.LLM_TRACE_FILE)
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out
