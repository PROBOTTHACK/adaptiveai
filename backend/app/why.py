"""The "Why?" drawer (FULL_SPEC section 11, M9a): why a topic is where it is, in plain sentences, read from `decisions`
(Path Controller, re-plans) and the topic's submitted tests (`node_attempts`). Read-only; never returns prompts,
questions or answer keys."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine import node_assessment as arules
from app.models import Decision, Goal, Node, NodeAttempt, RemedialItem, RemedialLink, Subtopic

RULE_SOURCES = ("heuristic", "rule", "mock", "template", "")
# kind -> (title, the fixed rule that applies). The rationale (often the AI's) comes from the decision row.
KIND_TEXT: dict[str, tuple[str, str]] = {
    "retry": ("Try the test again", "A near miss on a first failure: retry without extra work."),
    "retry_with_focus": ("Review the weak subtopics, then retry",
                         "A failed topic test lists the lessons of its weak subtopics again."),
    "branch_prereq": ("Opened refreshers on earlier topics",
                      "A failure traced to a prerequisite pauses the topic until a refresher on it is passed."),
    "branch_micro": ("Opened refreshers inside this topic",
                     "Failing the same subtopics again pauses the topic until short refreshers on them are passed."),
    "reopen": ("Brought a skipped topic back for review",
               "A wrong review question on a topic you tested out of adds a review refresher."),
    "prune": ("Dropped a refresher", "A refresher is dropped when you mastered it another way."),
    "merge": ("Back to the topic", "When every refresher of a paused topic is done, the topic continues."),
    "struggling": ("Marked as struggling", "Several failed tries on a refresher flag it for the Monitor."),
    "hard_pool": ("Harder diagnostic", "After 3 topics tested out in a row, the next diagnostic draws hard questions "
                                       "first."),
    "replan": ("Re-plan offered", "Being behind your pace for several days offers a re-ordered roadmap."),
    "intent": ("You asked AdaptiveAI", "A typed request becomes one action from a fixed list; nothing happens until you "
                                       "confirm it."),
}
REPLAN_STATE = {True: "Re-plan accepted"}
INTENT_STATE = {True: "Your request was carried out"}


def _at(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _pct(x: float | None) -> int:
    return round((x or 0) * 100)


def decision_entry(d: Decision, titles: dict[str, str] | None = None) -> dict:
    title, rule = KIND_TEXT.get(d.kind, (d.kind.replace("_", " ").capitalize(), ""))
    if d.kind == "replan":
        title = REPLAN_STATE.get(d.accepted, "Re-plan offered")
    if d.kind == "intent":
        title = INTENT_STATE.get(d.accepted, "You asked AdaptiveAI")
    out = d.output or {}
    items = [titles.get(r, r) for r in out.get("items", [])] if titles else out.get("items", [])
    inputs = {k: v for k, v in {"topic": out.get("node"), "refreshers": items or None,
                                "weak_subtopics": out.get("weak_subtopics") or None,
                                "summary": out.get("summary")}.items() if v}
    return {"id": f"d{d.id}", "at": _at(d.created_at), "kind": d.kind, "title": title, "rule": rule,
            "rationale": d.rationale or "", "source": d.source or "heuristic",
            "ai": (d.source or "") not in RULE_SOURCES, "inputs": inputs}


def attempt_entry(a: NodeAttempt, sub_titles: dict[str, str]) -> dict:
    """One submitted diagnostic / topic test / refresher test, explained with the engine's own thresholds."""
    per = a.per_subtopic or {}
    weak = [sub_titles.get(k, k) for k in arules.weak_subtopics(per)]
    n = len(a.questions or [])
    right = round((a.score or 0) * n)
    score = f"{right}/{n} ({_pct(a.score)}%)"
    if a.kind == "diagnostic":
        title = f"Diagnostic {score} -> {a.outcome}"
        rule = (f"Test out at {_pct(arules.DIAG_SKIP)}% with no subtopic under {_pct(arules.DIAG_SUBTOPIC_FLOOR)}%; "
                f"from {_pct(arules.DIAG_PARTIAL)}% only the weak subtopics stay to learn.")
    elif a.kind == "gate":
        title = f"Topic test {score} -> {'passed' if a.outcome == 'passed' else 'not passed'}"
        rule = f"The topic test passes at {_pct(arules.GATE_PASS)}%."
    else:
        title = f"Refresher test {score} -> {a.outcome or 'submitted'}"
        rule = "A refresher is done when its short test is passed."
    rationale = f"Weak: {', '.join(weak)}." if weak else ""
    return {"id": f"a{a.id}", "at": _at(a.submitted_at or a.created_at), "kind": f"test_{a.kind}", "title": title,
            "rule": rule, "rationale": rationale, "source": "rule", "ai": False,
            "inputs": {"score": _pct(a.score), "questions": n}}


def _item_titles(db: Session, goal_id: int) -> dict[str, str]:
    return {i.ref: i.title for i in db.scalars(select(RemedialItem).where(RemedialItem.goal_id == goal_id))}


def for_goal(db: Session, goal: Goal, node: Node | None = None, limit: int = 20) -> list[dict]:
    """Newest first. With `node`: decisions about that topic (and its refreshers) plus its submitted tests."""
    if goal.kind != "roadmap":
        return []
    titles = _item_titles(db, goal.id)
    rows = list(db.scalars(select(Decision).where(Decision.goal_id == goal.id).order_by(Decision.id.desc())))
    if node is None:
        return [decision_entry(d, titles) for d in rows[:limit]]
    refs = set(db.scalars(select(RemedialItem.ref).join(RemedialLink, RemedialLink.item_id == RemedialItem.id)
                          .where(RemedialLink.node_id == node.id)))
    refs.add(f"node:{node.key}")
    mine = [decision_entry(d, titles) for d in rows
            if (d.output or {}).get("node") == node.key or (d.output or {}).get("ref") in refs]
    subs = {s.key: s.title for s in db.scalars(select(Subtopic).where(Subtopic.node_id == node.id))}
    tests = [attempt_entry(a, subs) for a in db.scalars(select(NodeAttempt).where(
        NodeAttempt.goal_id == goal.id, NodeAttempt.node_id == node.id, NodeAttempt.submitted_at.is_not(None)))]
    return sorted(mine + tests, key=lambda e: e["at"] or "", reverse=True)[:limit]
