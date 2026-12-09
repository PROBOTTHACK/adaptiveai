"""Learner Monitor (FULL_SPEC 2.6 + 6.6, M8b): pace, struggle, engagement, retention; one coaching note a day.

Mostly heuristic (`engine/monitor.py`). `measure` reads the goal's activity and stores today's pace snapshot and
events in `learner_signals` (behind, ahead, struggling, idle). `coach` writes a 2-3 sentence note with a suggested
action from a fixed list: live -> router task `coach_note` (numbers and topic titles only, never the learner), mock or
failure -> a template. The action is advice: Python acts on nothing the note says (a re-plan is offered by the rule
in `agents/replanner.py`). The note is cached per goal per day, so live mode spends at most one call a day.
"""
import logging
from datetime import date, datetime, timezone

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config, lesson_flow, node_flow
from app.agents import AgentResult
from app.engine import monitor as rules
from app.engine.graph_store import active_curriculum
from app.llm import router
from app.models import Curriculum, Decision, Goal, LearnerSignal, LessonProgress, NodeAttempt, RemedialItem, RemedialLink

log = logging.getLogger(__name__)
ACTIONS = ("add_review_day", "slow_down", "compress", "drop_optional", "none")
SYSTEM = ("You are a supportive study coach in a tutoring app. Output ONLY valid JSON matching the given shape. No "
          "prose outside it, no markdown fences. Be concrete and kind; never invent numbers.")


class CoachNote(BaseModel):
    note: str = Field(min_length=20, max_length=400)
    action: str = Field(pattern="^(" + "|".join(ACTIONS) + ")$")


def today() -> date:
    """Today's UTC date (tests monkeypatch this). UTC like every stored timestamp, so a roadmap created just after
    local midnight is not counted as a day old."""
    return datetime.now(timezone.utc).date()


def start_date(db: Session, goal_id: int) -> date:
    """The roadmap's start: its first curriculum, kept across re-plans."""
    first = db.scalar(select(func.min(Curriculum.created_at)).where(Curriculum.goal_id == goal_id))
    return first.date() if first else today()


def _activity(db: Session, goal_id: int) -> set[date]:
    days = {r.date() for r in db.scalars(select(LessonProgress.completed_at).where(
        LessonProgress.goal_id == goal_id, LessonProgress.completed_at.is_not(None)))}
    days |= {r.date() for r in db.scalars(select(NodeAttempt.submitted_at).where(
        NodeAttempt.goal_id == goal_id, NodeAttempt.submitted_at.is_not(None)))}
    return days


def _signal(db: Session, goal_id: int, kind: str, day: date, node_id: int | None = None) -> LearnerSignal | None:
    return db.scalar(select(LearnerSignal).where(LearnerSignal.goal_id == goal_id, LearnerSignal.kind == kind,
                                                 LearnerSignal.day == day, LearnerSignal.node_id.is_(None)
                                                 if node_id is None else LearnerSignal.node_id == node_id))


def _struggle(db: Session, goal: Goal, tops: list[dict], states: dict) -> list[dict]:
    attempts = list(db.scalars(select(NodeAttempt).where(NodeAttempt.goal_id == goal.id, NodeAttempt.kind == "gate",
                                                         NodeAttempt.submitted_at.is_not(None))))
    flagged = set()  # topics waiting on a refresher that the Path Controller marked as struggling
    for d in db.scalars(select(Decision).where(Decision.goal_id == goal.id, Decision.kind == "struggling")):
        item = db.scalar(select(RemedialItem).where(RemedialItem.goal_id == goal.id,
                                                    RemedialItem.ref == d.output.get("ref")))
        if item:
            flagged |= {link.node_id for link in db.scalars(select(RemedialLink).where(RemedialLink.item_id == item.id))}
    out = []
    for t in tops:
        status = states[t["key"]].status
        mine = [a for a in attempts if a.node_id == t["id"]]
        if t["kind"] == "project" or (status not in rules.LEARNING and not mine):
            continue
        minutes = db.scalar(select(func.coalesce(func.sum(LessonProgress.minutes_spent), 0)).where(
            LessonProgress.goal_id == goal.id, LessonProgress.node_id == t["id"])) or 0
        refreshers = db.scalar(select(func.count()).select_from(RemedialLink).where(RemedialLink.node_id == t["id"])) or 0
        score = rules.struggle(max((a.score for a in mine), default=None), len(mine), minutes, t["est_hours"], refreshers)
        out.append({"node_id": t["id"], "key": t["key"], "title": t["title"], "score": score, "status": status,
                    "struggling": score >= config.STRUGGLING or t["id"] in flagged})
    return sorted(out, key=lambda x: -x["score"])


def _retention(db: Session, goal: Goal, tops: list[dict], states: dict, day: date) -> list[dict]:
    reviews: dict[str, bool] = {}
    for a in db.scalars(select(NodeAttempt).where(NodeAttempt.goal_id == goal.id, NodeAttempt.review.is_not(None))
                        .order_by(NodeAttempt.id)):
        if a.review and a.review.get("node_key"):
            reviews[a.review["node_key"]] = bool(a.review.get("correct"))
    out = []
    for t in tops:
        st = states[t["key"]]
        if st.status not in rules.DONE or t["kind"] == "project":
            continue
        since = (day - st.updated_at.date()).days if st.updated_at else 0
        risk = rules.retention_risk(since, st.status == "skipped", reviews.get(t["key"]))
        out.append({"node_id": t["id"], "key": t["key"], "title": t["title"], "risk": risk})
    return sorted(out, key=lambda x: -x["risk"])


def measure(db: Session, goal: Goal, day: date | None = None) -> dict:
    """The goal's numbers for `day`; stores the day's pace snapshot and new events. Flushes."""
    day = day or today()
    cur = active_curriculum(db, goal.id)
    tops, states, _ = node_flow.ensure_states(db, goal)
    statuses = {k: s.status for k, s in states.items()}
    share = {}
    for t in tops:
        if statuses[t["key"]] in rules.LEARNING and t["kind"] != "project":
            c = lesson_flow.counts(db, goal, t, states[t["key"]])
            share[t["key"]] = c["done"] / c["total"] if c and c["total"] else 0.0
    start = start_date(db, goal.id)
    planned = rules.planned_hours(tops, rules.week_now(start, day))
    done = rules.done_hours(tops, statuses, share)
    pace = rules.pace(done, planned)
    previous = db.scalar(select(LearnerSignal).where(LearnerSignal.goal_id == goal.id, LearnerSignal.kind == "pace",
                                                     LearnerSignal.day < day).order_by(LearnerSignal.day.desc()).limit(1))
    snap = _signal(db, goal.id, "pace", day)
    value = {**pace, "done_hours": done, "planned_hours": planned, "curriculum": cur.id}
    if snap is None:
        db.add(LearnerSignal(goal_id=goal.id, kind="pace", day=day, value=value))
        if pace["status"] in ("behind", "ahead") and (previous is None or previous.value.get("status") != pace["status"]):
            db.add(LearnerSignal(goal_id=goal.id, kind=pace["status"], day=day, value={"ratio": pace["ratio"]}))
    else:
        snap.value = value
    db.flush()
    snaps = {s.day: s.value.get("status") for s in db.scalars(select(LearnerSignal).where(
        LearnerSignal.goal_id == goal.id, LearnerSignal.kind == "pace"))}
    active = _activity(db, goal.id)
    idle = rules.idle_days(active, day, start)
    if idle >= config.IDLE_DAYS and _signal(db, goal.id, "idle", day) is None:
        db.add(LearnerSignal(goal_id=goal.id, kind="idle", day=day, value={"days": idle}))
    struggle = _struggle(db, goal, tops, states)
    for s in struggle:
        if s["struggling"] and db.scalar(select(LearnerSignal.id).where(
                LearnerSignal.goal_id == goal.id, LearnerSignal.kind == "struggling",
                LearnerSignal.node_id == s["node_id"])) is None:
            db.add(LearnerSignal(goal_id=goal.id, node_id=s["node_id"], kind="struggling", day=day,
                                 value={"score": s["score"]}))
    db.flush()
    return {"day": day.isoformat(), "pace": {**pace, "done_hours": done, "planned_hours": planned,
                                             "behind_days": rules.behind_days(snaps, day)},
            "engagement": rules.engagement(active, day), "idle_days": idle, "struggle": struggle,
            "retention": _retention(db, goal, tops, states, day), "week": int(rules.week_now(start, day)) + 1}


def template_note(numbers: dict) -> dict:
    pace, struggling = numbers["pace"], [s for s in numbers["struggle"] if s["struggling"]]
    if pace["status"] == "behind" and pace["behind_days"] >= config.REPLAN_BEHIND_DAYS:
        return {"note": f"You've been behind plan for {pace['behind_days']} days. That's fine: let's make the plan "
                        "fit your time instead of the other way round.", "action": "drop_optional"}
    if struggling:
        return {"note": f"{struggling[0]['title']} is taking more effort than planned. A slower review day on it now "
                        "will make the next topics easier.", "action": "add_review_day"}
    if pace["status"] == "behind":
        return {"note": f"You've done {pace['done_hours']:g} of the {pace['planned_hours']:g} hours planned so far. "
                        "Short daily sessions help you catch up.", "action": "compress"}
    if numbers["idle_days"] >= config.IDLE_DAYS:
        return {"note": f"It's been {numbers['idle_days']} days since your last session. Pick up one short lesson "
                        "today to get back into it.", "action": "none"}
    if pace["status"] == "ahead":
        return {"note": "You're ahead of plan. Keep the rhythm, and use spare time to review what you skipped.",
                "action": "none"}
    return {"note": "You're on track. Keep going one lesson at a time.", "action": "none"}


def _prompt(goal: Goal, numbers: dict) -> str:
    p = numbers["pace"]
    hard = ", ".join(f"{s['title']} ({s['score']:.2f})" for s in numbers["struggle"][:3]) or "none"
    return (f"Pace: {p['status']} (done {p['done_hours']} of {p['planned_hours']} planned hours, ratio {p['ratio']}, "
            f"behind for {p['behind_days']} days)\nActive days in the last week: {round(numbers['engagement'] * 7)}\n"
            f"Days since the last session: {numbers['idle_days']}\nHardest topics (struggle 0-1): {hard}\n"
            "Write a 2-3 sentence coaching note and pick one suggested action.\n"
            f'Shape: {{"note": str, "action": {" | ".join(repr(a) for a in ACTIONS)}}}')


def coach(db: Session, goal: Goal, numbers: dict, day: date | None = None, mode: str | None = None) -> dict:
    """The day's note {note, action, source}: cached, else LLM (live) or template."""
    day = day or today()
    row = _signal(db, goal.id, "coach", day)
    if row is not None:
        return row.value
    res = AgentResult(template_note(numbers), "template", "from the numbers")
    if (mode or config.LLM_MODE) == "live":
        try:
            with router.log_to(db, goal.id):
                got = router.generate("coach_note", router.messages(SYSTEM, _prompt(goal, numbers)), CoachNote,
                                      mode="live", agent="monitor")
            if got.data:
                res = AgentResult(got.data, got.source, "written by the coach model")
        except Exception:  # never surface raw LLM errors
            log.exception("coach_note crashed")
    value = {"note": res.data["note"], "action": res.data["action"], "source": res.source[:40]}
    db.add(LearnerSignal(goal_id=goal.id, kind="coach", day=day, value=value))
    db.flush()
    return value
