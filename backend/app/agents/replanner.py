"""Re-plan (FULL_SPEC 6.7, M8b): when a learner has been behind for REPLAN_BEHIND_DAYS days, offer a roadmap v2.

The offer is a `decision` (kind replan, accepted=false): never applied silently. Heuristic (`engine/replan.py`): drop
optional leaf topics lowest-evidence-first until the remaining topics fit the weeks left; reschedule from this week.
Live mode may ask router task `replan_order` for a compressed order + drops (prompt: topic titles, hours, priority,
evidence counts; never the learner); `engine/replan.check_proposal` validates it, else the heuristic. Accepting stores
a new curriculum version and carries every topic's state, lesson progress and refresher links over by key.
"""
import hashlib
import json
import logging
from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, node_flow
from app.agents import AgentResult
from app.engine import replan as rules
from app.engine.graph_store import active_curriculum, store_plan
from app.llm import router
from app.models import (Decision, Goal, LessonContent, LessonProgress, Node, NodeQuestionPool, NodeState,
                        RemedialItem, RemedialLink)

log = logging.getLogger(__name__)
SYSTEM = ("You reorganise a learner's remaining study roadmap so it fits the time left. Output ONLY valid JSON "
          "matching the given shape. No prose, no markdown fences. Only optional topics may be dropped.")
DISMISSED = "dismissed"


class ReplanOrder(BaseModel):
    order: list[str] = Field(min_length=1, max_length=40)
    drop: list[str] = Field(default_factory=list, max_length=20)
    rationale: str = Field("", max_length=400)


def _digest(cur_id: int, statuses: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps([cur_id, sorted(statuses.items())]).encode()).hexdigest()


def _state(db: Session, goal: Goal):
    cur = active_curriculum(db, goal.id)
    tops, states, _ = node_flow.ensure_states(db, goal)
    return cur, tops, {k: s.status for k, s in states.items()}


def _prompt(tops, statuses, weeks, hours) -> str:
    rows = "\n".join(f"- {t['key']}: {t['title']} | {t['est_hours']}h | {t['priority']} | in "
                     f"{(t.get('evidence') or {}).get('mentioned_in', 0)} sources | needs: "
                     f"{', '.join(p for p in t['prereqs'] if statuses.get(p) not in rules.DONE) or '-'}"
                     for t in tops if statuses.get(t["key"]) not in rules.DONE)
    return (f"Time left: {weeks} weeks x {hours} hours.\nRemaining topics (key: title | hours | priority | evidence "
            f"| prerequisites):\n{rows}\nDrop only nice_to_have topics that nothing kept needs, so the rest fits. "
            "List every kept topic in `order`, prerequisites first.\n"
            'Shape: {"order": [key, ...], "drop": [key, ...], "rationale": str}')


def propose(tops, statuses, week: int, weeks: int, hours: float, role: str,
            mode: str | None = None) -> AgentResult | None:
    """AgentResult(data={plan, summary}, source) or None when no change helps."""
    if (mode or config.LLM_MODE) == "live":
        try:
            res = router.generate("replan_order", router.messages(SYSTEM, _prompt(tops, statuses, weeks, hours)),
                                  ReplanOrder, mode="live", agent="replanner")
            if res.data:
                plan, summary = rules.check_proposal(res.data, tops, statuses, week, weeks, hours, role)
                return AgentResult({"plan": plan, "summary": summary}, res.source,
                                   res.data.get("rationale") or "compressed by the planner model")
        except ValueError as e:
            log.warning("replan proposal rejected: %s", e)
        except Exception:
            log.exception("replan_order crashed")
    got = rules.heuristic(tops, statuses, week, weeks, hours, role)
    if got is None:
        return None
    plan, summary = got
    return AgentResult({"plan": plan, "summary": summary}, "heuristic",
                       "Dropped optional topics, least evidence first, so the rest fits your time.")


def _offer_out(d: Decision) -> dict:
    return {"decision_id": d.id, "source": d.source, "rationale": d.rationale, **d.output["summary"]}


def offer(db: Session, goal: Goal, numbers: dict, day: date, force: bool = False) -> dict | None:
    """The pending re-plan offer, creating one when the learner has been behind long enough (or now, with `force`:
    the learner asked for it through the intent box). Flushes."""
    cur, tops, statuses = _state(db, goal)
    digest = _digest(cur.id, statuses)
    rows = list(db.scalars(select(Decision).where(Decision.goal_id == goal.id, Decision.kind == "replan",
                                                  Decision.accepted.is_(False)).order_by(Decision.id.desc())))
    snoozed = any(r.rationale == DISMISSED and r.created_at.date() > day - timedelta(days=config.REPLAN_SNOOZE_DAYS)
                  for r in rows)
    pending = next((r for r in rows if r.rationale != DISMISSED and r.input_digest == digest), None)
    if pending is not None:  # still valid for this roadmap state, also when the learner asked for it
        return _offer_out(pending)
    if not force and (numbers["pace"]["behind_days"] < config.REPLAN_BEHIND_DAYS or snoozed):
        return None
    weeks = rules.weeks_left(day, goal.deadline)
    with router.log_to(db, goal.id):
        res = propose(tops, statuses, numbers["week"], weeks, goal.weekly_hours, cur.role)
    if res is None:
        return None
    row = Decision(goal_id=goal.id, agent="replanner", kind="replan", input_digest=digest,
                   output={"plan": res.data["plan"], "summary": res.data["summary"]}, source=res.source[:60],
                   rationale=res.rationale[:1000], accepted=False)
    db.add(row)
    db.flush()
    return _offer_out(row)


def _decision(db: Session, goal: Goal, decision_id: int) -> Decision:
    d = db.get(Decision, decision_id)
    if d is None or d.goal_id != goal.id or d.kind != "replan":
        raise LookupError("re-plan not found")
    if d.accepted or d.rationale == DISMISSED:
        raise ValueError("This re-plan was already handled.")
    return d


def dismiss(db: Session, goal: Goal, decision_id: int) -> None:
    d = _decision(db, goal, decision_id)
    d.rationale, d.created_at = DISMISSED, datetime.now(timezone.utc)
    db.commit()


def accept(db: Session, goal: Goal, decision_id: int) -> dict:
    """Store the offered plan as the new curriculum version and carry progress over by topic key. Commits."""
    d = _decision(db, goal, decision_id)
    old, tops, statuses = _state(db, goal)
    if d.input_digest != _digest(old.id, statuses):
        raise ValueError("Your progress changed since this re-plan was made. Reopen the roadmap for a fresh one.")
    old_states = {s.node_id: s for s in db.scalars(select(NodeState).where(NodeState.goal_id == goal.id))}
    old_ids = {t["key"]: t["id"] for t in tops}
    new = store_plan(db, goal.id, d.output["plan"], old.source)  # same source: template-scoped pools still apply
    new.sources, new.evidence_kind = list(old.sources or []), old.evidence_kind
    new.rationale = (f"Re-plan of version {old.version}: " + d.rationale)[:2000]
    new_ids = {n.key: n.id for n in db.scalars(select(Node).where(Node.curriculum_id == new.id))}
    for key, new_id in new_ids.items():
        st = old_states.get(old_ids.get(key))
        if st is not None:
            db.add(NodeState(goal_id=goal.id, node_id=new_id, status=st.status, weak_subtopics=list(st.weak_subtopics or []),
                             paused_from=st.paused_from, updated_at=st.updated_at))
        for lp in db.scalars(select(LessonProgress).where(LessonProgress.goal_id == goal.id,
                                                          LessonProgress.node_id == old_ids.get(key))):
            db.add(LessonProgress(goal_id=goal.id, node_id=new_id, lesson_key=lp.lesson_key, status=lp.status,
                                  minutes_spent=lp.minutes_spent, started_at=lp.started_at,
                                  completed_at=lp.completed_at))
        for link in db.scalars(select(RemedialLink).join(RemedialItem, RemedialItem.id == RemedialLink.item_id)
                               .where(RemedialLink.node_id == old_ids.get(key), RemedialItem.status == "open")):
            db.add(RemedialLink(item_id=link.item_id, node_id=new_id, position=link.position))
    if not old.source.startswith("template:"):  # generated pools and lessons belong to the curriculum's scope
        old_scope, new_scope = f"cur:{old.id}", f"cur:{new.id}"
        for p in db.scalars(select(NodeQuestionPool).where(NodeQuestionPool.scope == old_scope)):
            db.add(NodeQuestionPool(scope=new_scope, node_key=p.node_key, level=p.level, questions=p.questions,
                                    served_by=p.served_by, verified_by=p.verified_by))
        for c in db.scalars(select(LessonContent).where(LessonContent.scope == old_scope)):
            db.add(LessonContent(scope=new_scope, node_key=c.node_key, lesson_key=c.lesson_key, level=c.level,
                                 version=c.version, content=c.content, sources=c.sources, grounded=c.grounded,
                                 served_by=c.served_by))
    d.accepted = True
    db.flush()
    node_flow.ensure_states(db, goal)
    db.commit()
    return {"curriculum_version": new.version, "dropped": d.output["summary"]["dropped"]}
