"""Re-plan rules (FULL_SPEC 6.7, M8b). Pure Python.

Remaining topics (not passed/skipped) must fit the weeks left: optional (`nice_to_have`) leaf topics are dropped
lowest-evidence-first (M3's rule, `engine/curriculum._drop`) until they do; must-haves are never dropped or changed.
The rest is rescheduled from the current week; finished topics keep their weeks. An AI proposal (`order`, `drop`) is
checked by `check_proposal` against the same rules.
"""
import math

from app.engine.curriculum import _drop, _order, _schedule
from app.engine.graph_store import check_plan

DONE = ("passed", "skipped")


def _node(t: dict) -> dict:
    return {"key": t["key"], "title": t["title"], "summary": t.get("summary", ""), "est_hours": float(t["est_hours"]),
            "priority": t["priority"], "kind": t["kind"], "prereqs": list(t["prereqs"]),
            "subtopics": [dict(s) for s in t["subtopics"]], "evidence": dict(t.get("evidence") or {}),
            "week_start": t.get("week_start"), "week_end": t.get("week_end")}


def weeks_left(today, deadline) -> int:
    return max(1, math.ceil((deadline - today).days / 7))


def _remaining(tops: list[dict], statuses: dict[str, str]) -> dict[str, dict]:
    left = {t["key"]: _node(t) for t in tops if statuses.get(t["key"]) not in DONE}
    for n in left.values():  # finished prerequisites no longer constrain the order
        n["prereqs"] = [p for p in n["prereqs"] if p in left]
    return left


def _assemble(tops, statuses, left: dict[str, dict], order: list[str], week: int, hours: float, role: str) -> dict:
    """Schedule `left` in `order` from `week`; finished topics keep their weeks."""
    _schedule(left, order, hours)
    for n in left.values():
        n["week_start"] += week - 1
        n["week_end"] += week - 1
    out = []
    for t in tops:
        if statuses.get(t["key"]) in DONE:
            out.append(_node(t))
        elif t["key"] in left:
            out.append(left[t["key"]])
    keys = {n["key"] for n in out}
    for n in out:
        n["prereqs"] = [p for p in n["prereqs"] if p in keys]
    plan = {"role": role, "nodes": out}
    check_plan(plan)
    return plan


def heuristic(tops: list[dict], statuses: dict[str, str], week: int, weeks: int, hours: float,
              role: str) -> tuple[dict, dict] | None:
    """(plan, summary) or None when nothing would change (no optional topic to drop)."""
    left = _remaining(tops, statuses)
    if not left:
        return None
    order = _order(left)
    report = {"dropped": []}
    capacity = weeks * hours
    while sum(n["est_hours"] for n in left.values()) > capacity and _drop(left, order, report):
        pass
    while _schedule({k: dict(v) for k, v in left.items()}, order, hours) > weeks and _drop(left, order, report):
        pass
    if not report["dropped"]:
        return None
    plan = _assemble(tops, statuses, left, [k for k in order if k in left], week, hours, role)
    return plan, summary(plan, report["dropped"], week, weeks, hours, left)


def summary(plan: dict, dropped: list[str], week: int, weeks: int, hours: float, left: dict) -> dict:
    ends = max((n["week_end"] for n in plan["nodes"]), default=week)
    need = round(sum(n["est_hours"] for n in left.values()), 1)
    return {"dropped": dropped, "ends_week": ends, "deadline_week": week + weeks - 1, "hours_needed": need,
            "hours_available": round(weeks * hours, 1), "fits": ends <= week + weeks - 1}


def check_proposal(proposal: dict, tops: list[dict], statuses: dict[str, str], week: int, weeks: int, hours: float,
                   role: str) -> tuple[dict, dict]:
    """Validate an AI proposal {order: [keys], drop: [keys]}: drops must be optional topics nothing kept depends on,
    order must list every kept remaining topic once and respect prerequisites. Raises ValueError."""
    left = _remaining(tops, statuses)
    drop = [str(k) for k in proposal.get("drop") or []]
    for k in drop:
        if k not in left or left[k]["priority"] != "nice_to_have" or left[k]["kind"] == "project":
            raise ValueError(f"{k}: only remaining optional topics can be dropped")
    kept = {k: v for k, v in left.items() if k not in drop}
    if any(p in drop for n in kept.values() for p in n["prereqs"]):
        raise ValueError("a kept topic depends on a dropped one")
    order = [str(k) for k in proposal.get("order") or []]
    if sorted(order) != sorted(kept):
        raise ValueError("order must list every kept topic once")
    seen: set[str] = set()
    for k in order:
        if any(p not in seen for p in kept[k]["prereqs"]):
            raise ValueError(f"{k} comes before one of its prerequisites")
        seen.add(k)
    if not drop:
        raise ValueError("nothing dropped: no change to offer")
    titles = [left[k]["title"] for k in drop]
    plan = _assemble(tops, statuses, kept, order, week, hours, role)
    return plan, summary(plan, titles, week, weeks, hours, kept)
