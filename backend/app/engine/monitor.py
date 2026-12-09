"""Learner Monitor formulas (FULL_SPEC 6.6, M8b). Pure Python: numbers in, numbers out. Constants in config.py.

Topics are node_flow.topics() dicts (est_hours, week_start, week_end, kind, priority, ...).
"""
from datetime import date

from app import config

DONE = ("passed", "skipped")
LEARNING = ("open", "partial", "paused")


def week_now(start: date, today: date) -> float:
    """Weeks elapsed since the roadmap started (0.0 on day one)."""
    return max(0.0, (today - start).days / 7)


def planned_hours(tops: list[dict], weeks_elapsed: float) -> float:
    """Hours the schedule expected by now: each topic's hours spread evenly over its weeks."""
    total = 0.0
    for t in tops:
        start, end = t.get("week_start"), t.get("week_end")
        if not start or not end:
            continue
        span = end - start + 1
        share = min(max((weeks_elapsed - (start - 1)) / span, 0.0), 1.0)
        total += t["est_hours"] * share
    return round(total, 2)


def done_hours(tops: list[dict], statuses: dict[str, str], lesson_share: dict[str, float]) -> float:
    """Hours of finished topics, plus the completed share of lessons for topics being learned."""
    total = 0.0
    for t in tops:
        status = statuses.get(t["key"])
        if status in DONE:
            total += t["est_hours"]
        elif status in LEARNING:
            total += t["est_hours"] * min(max(lesson_share.get(t["key"], 0.0), 0.0), 1.0)
    return round(total, 2)


def pace(done: float, planned: float) -> dict:
    """{ratio, status}: ahead >= PACE_AHEAD, on_track >= PACE_ON_TRACK, behind otherwise."""
    if planned < config.PACE_MIN_PLANNED_HOURS:
        return {"ratio": 1.0, "status": "on_track"}
    ratio = round(done / planned, 2)
    status = "ahead" if ratio >= config.PACE_AHEAD else "on_track" if ratio >= config.PACE_ON_TRACK else "behind"
    return {"ratio": ratio, "status": status}


def struggle(best_score: float | None, attempts: int, minutes: float, est_hours: float, refreshers: int) -> float:
    """0.4(1 - best) + 0.25 min(attempts-1, 3)/3 + 0.2 clamp(time/est - 1, 0, 1) + 0.15 min(refreshers/2, 1)."""
    best = best_score if best_score is not None else 1.0  # no test yet: no evidence of struggle from scores
    over = minutes / (est_hours * 60) - 1 if est_hours > 0 else 0.0
    score = (0.4 * (1 - best) + 0.25 * min(max(attempts - 1, 0), 3) / 3 + 0.2 * min(max(over, 0.0), 1.0)
             + 0.15 * min(refreshers / 2, 1.0))
    return round(score, 3)


def engagement(active_days: set[date], today: date) -> float:
    """Share of the last 7 days (today included) with any activity."""
    return round(sum(1 for d in active_days if 0 <= (today - d).days < 7) / 7, 2)


def idle_days(active_days: set[date], today: date, since: date) -> int:
    """Days since the last activity (or since the roadmap started)."""
    last = max((d for d in active_days if d <= today), default=since)
    return max(0, (today - last).days)


def retention_risk(days_since_done: int, skipped: bool, review_correct: bool | None) -> float:
    """1.0 after a missed review question; else grows to 1.0 over RETENTION_DAYS (x1.5 for skipped topics)."""
    if review_correct is False:
        return 1.0
    risk = min(1.0, max(days_since_done, 0) / config.RETENTION_DAYS) * (1.5 if skipped else 1.0)
    if review_correct:
        risk /= 2  # a correct review answer refreshes it
    return round(min(risk, 1.0), 2)


def behind_days(snapshots: dict[date, str], today: date) -> int:
    """Length in days of the current run of 'behind' snapshots, ending at the newest one (days without a snapshot
    inside the run count: an idle learner falls further behind). 0 when the newest snapshot is not 'behind'."""
    days = sorted((d for d in snapshots if d <= today), reverse=True)
    if not days or snapshots[days[0]] != "behind":
        return 0
    first = days[0]
    for d in days:
        if snapshots[d] != "behind":
            break
        first = d
    return (today - first).days + 1
