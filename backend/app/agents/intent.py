"""Intent router agent (M9b): a typed request -> one proposed action the learner confirms.

Live: router task `intent_route` (prompt = the typed text + the roadmap's topic keys and titles; never the learner's
name, answers or scores). Mock or any failure: `engine/intent.heuristic`. Every proposal passes
`engine/intent.validate`. A proposal is stored as a `decision` (kind intent, accepted=false) and nothing happens
until `confirm`, where Python carries the action out with existing logic. The LLM never grades or unlocks.
"""
import hashlib
import logging

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import config, node_flow
from app.agents import monitor, replanner
from app.engine import intent as rules
from app.llm import router
from app.models import Decision, Goal

log = logging.getLogger(__name__)
SYSTEM = ("You route a learner's request in a study app to ONE action from a fixed list. Output ONLY valid JSON "
          "matching the given shape. No prose outside it, no markdown fences. Never invent topic keys.")


class IntentProposal(BaseModel):
    action: str = Field(pattern="^(" + "|".join(rules.ACTIONS) + ")$")
    topic: str | None = Field(None, max_length=80)
    hours: float | None = Field(None, ge=0, le=200)
    rationale: str = Field("", max_length=300)


def _prompt(text: str, topics: list[dict]) -> str:
    rows = "\n".join(f"- {t['key']}: {t['title']}" for t in topics)
    return (f"Request: {text}\nRoadmap topics (key: title):\n{rows}\n"
            "Actions: open (open a topic), test_out (the learner already knows a topic and wants to test out of it), "
            "explain (why a topic or the roadmap is the way it is; topic optional), set_weekly_hours (new weekly study "
            "time; put the number in hours), replan (re-plan the remaining topics), unknown (anything else).\n"
            "topic must be one of the keys above or null.\n"
            f'Shape: {{"action": {" | ".join(repr(a) for a in rules.ACTIONS)}, "topic": key | null, '
            '"hours": number | null, "rationale": str}')


def _state(db: Session, goal: Goal):
    tops, states, _ = node_flow.ensure_states(db, goal)
    return tops, {k: s.status for k, s in states.items()}


def route(db: Session, goal: Goal, text: str, mode: str | None = None) -> dict:
    """Propose one action for `text`. Commits (the proposal is stored before the response)."""
    text = " ".join(text.split())[:rules.MAX_TEXT]
    tops, statuses = _state(db, goal)
    db.commit()  # never hold a write across the LLM call
    guess = rules.heuristic(text, tops)
    res = rules.validate(guess, tops, statuses, goal.weekly_hours)
    source, rationale = "heuristic", "Matched by keywords."
    if (mode or config.LLM_MODE) == "live":
        try:
            with router.log_to(db, goal.id):
                got = router.generate("intent_route", router.messages(SYSTEM, _prompt(text, tops)), IntentProposal,
                                      mode="live", agent="intent")
            if got.data:
                checked = rules.validate(got.data, tops, statuses, goal.weekly_hours)
                if checked["action"] != "unknown" or res["action"] == "unknown":
                    res, source = checked, got.source
                    rationale = got.data.get("rationale") or "Understood by the intent model."
        except Exception:  # never surface raw LLM errors
            log.exception("intent_route crashed")
    out = {**res, "source": source[:40], "rationale": rationale, "decision_id": None}
    if res["action"] == "unknown":
        db.commit()  # the agent_runs row, if any
        return out
    row = Decision(goal_id=goal.id, agent="intent", kind="intent",
                   input_digest=hashlib.sha256(text.encode()).hexdigest(),
                   output={"text": text, "action": res["action"], "node": (res["topic"] or {}).get("key"),
                           "hours": res["hours"], "summary": res["confirm_text"]},
                   source=source[:60], rationale=(res["note"] or rationale)[:1000], accepted=False)
    db.add(row)
    db.commit()
    return {**out, "decision_id": row.id}


def confirm(db: Session, goal: Goal, decision_id: int) -> dict:
    """Carry out a stored proposal once. Raises LookupError (not this goal's) or ValueError (409)."""
    d = db.get(Decision, decision_id)
    if d is None or d.goal_id != goal.id or d.kind != "intent":
        raise LookupError("request not found")
    if d.accepted:
        raise ValueError("This request was already carried out.")
    out = d.output or {}
    action, key = out.get("action"), out.get("node")
    tops, _ = _state(db, goal)
    node_id = next((t["id"] for t in tops if t["key"] == key), None)
    result: dict = {"action": action, "navigate": None, "why": None, "hours": None, "replan": None, "message": ""}
    if action in ("open", "test_out"):
        if node_id is None:
            raise ValueError("That topic is no longer on your roadmap.")
        result["navigate"] = node_id
    elif action == "explain":
        result["why"] = {"node_id": node_id}
    elif action == "set_weekly_hours":
        goal.weekly_hours = float(out["hours"])
        result["hours"] = goal.weekly_hours
        result["message"] = f"Your plan now uses {goal.weekly_hours:g} hours a week."
    elif action == "replan":
        day = monitor.today()
        numbers = monitor.measure(db, goal, day)
        db.commit()  # the snapshot is saved before a possible LLM call
        result["replan"] = replanner.offer(db, goal, numbers, day, force=True)
        result["message"] = ("A re-plan is ready below: nothing changes until you accept it." if result["replan"] else
                             "Your roadmap already fits your time: there is nothing optional left to drop.")
    else:
        raise ValueError("Nothing to do for this request.")
    d.accepted = True
    db.commit()
    return result


def examples(db: Session, goal: Goal) -> list[str]:
    """Example requests for this roadmap (topic names from its own topics)."""
    tops, statuses = _state(db, goal)
    db.commit()
    return rules.examples(tops, statuses)
