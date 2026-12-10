"""Daily request limits of free tiers: skip a model whose quota for the day is used up, until its reset.

Two sources (providers.yaml):
- configured: `daily_caps: {<model>: <requests>}`, counted from today's `llm_requests` rows (seeded once per day per
  process, then counted in memory by `add`);
- learned: a 429 whose body names a daily quota (outcome `http_429_day`) marks the model exhausted until the next reset.
A provider's day starts at midnight in `reset_utc_offset` hours (Groq 0 = UTC, Gemini -8 = Pacific; no timezone
library, daylight saving ignored). Requests that never reached the provider (timeout, network) are not counted.
"""
import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

log = logging.getLogger(__name__)
DAILY = "http_429_day"
NOT_COUNTED = ("timeout", "network")
_lock = threading.Lock()
_state: dict[str, dict] = {}  # slot -> {"day": datetime, "used": int, "exhausted": bool}


def now() -> datetime:
    """Current UTC time (naive, like stored timestamps). Tests monkeypatch this."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def slot(p: dict) -> str:
    return p.get("slot") or f"{p['name']}/{p['model']}"


def day_start(p: dict, at: datetime | None = None) -> datetime:
    """Start (naive UTC) of the provider's current quota day."""
    at = at or now()
    shift = timedelta(hours=float(p.get("reset_utc_offset", 0) or 0))
    local = at + shift
    return datetime(local.year, local.month, local.day) - shift


def next_reset(p: dict, at: datetime | None = None) -> datetime:
    return day_start(p, at) + timedelta(days=1)


def cap_of(p: dict) -> int | None:
    value = (p.get("daily_caps") or {}).get(p["model"])
    return int(value) if value else None


def _seed_db(provider: str, model: str, since: datetime) -> tuple[int, bool]:
    """(requests counted since `since`, a daily-quota 429 seen) from `llm_requests`. Missing table -> (0, False)."""
    from sqlalchemy import func, select
    from sqlalchemy.exc import OperationalError

    from app.db import SessionLocal
    from app.models import LlmRequest

    q = select(func.count()).select_from(LlmRequest).where(
        LlmRequest.provider == provider, LlmRequest.model == model, LlmRequest.created_at >= since)
    try:
        with SessionLocal() as s:
            used = s.scalar(q.where(LlmRequest.outcome.not_in(NOT_COUNTED))) or 0
            hit = (s.scalar(q.where(LlmRequest.outcome == DAILY)) or 0) > 0
    except OperationalError:
        return 0, False
    return int(used), hit


SEED: Callable[[str, str, datetime], tuple[int, bool]] = _seed_db


def _entry(p: dict) -> dict:
    """Today's state for the slot, seeded from the database at the first use of each quota day."""
    start = day_start(p)
    key = slot(p)
    e = _state.get(key)
    if e is None or e["day"] != start:
        try:
            used, hit = SEED(p["name"], p["model"], start)
        except Exception:  # noqa: BLE001 - limits must never break a call
            log.warning("could not read today's requests for %s", key, exc_info=True)
            used, hit = 0, False
        e = _state[key] = {"day": start, "used": used, "exhausted": hit}
    return e


def reached(p: dict) -> bool:
    """True when the model's daily quota is known to be used up (configured cap reached, or a daily 429 today)."""
    with _lock:
        e = _entry(p)
        cap = cap_of(p)
        return e["exhausted"] or (cap is not None and e["used"] >= cap)


def add(p: dict, outcome: str) -> None:
    """Count one request that reached the provider; a daily-quota 429 exhausts the model until the reset."""
    if outcome in NOT_COUNTED:
        return
    with _lock:
        e = _entry(p)
        e["used"] += 1
        if outcome == DAILY:
            e["exhausted"] = True


def status(providers: list[dict]) -> list[dict]:
    """One row per configured model: {provider, model, cap, used_today, exhausted, reached, resets_at}."""
    out = []
    for prov in providers:
        for m in [prov["model"], *prov.get("fallback_models", [])]:
            p = {**prov, "model": m}
            with _lock:
                e = _entry(p)
                cap = cap_of(p)
                row = {"provider": prov["name"], "model": m, "cap": cap, "used_today": e["used"],
                       "exhausted": e["exhausted"], "reached": e["exhausted"] or (cap is not None and e["used"] >= cap),
                       "resets_at": next_reset(p).isoformat() + "Z"}
            out.append(row)
    return out


def reset() -> None:
    """Forget every slot (tests; a restart does the same)."""
    with _lock:
        _state.clear()
