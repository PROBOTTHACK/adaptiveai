"""Remedial branches for roadmap topics (FULL_SPEC 2.7 + section 6, M8a).

After a topic test: `after_gate` runs the Path Controller rules (engine/path_control.py; live: the AI root cause for
branch actions) and records a `decision`. A branch pauses the topic behind remedial items (mini-lesson + 3-4 question
test). Items are shared: one open item per goal and concept ref, linked to every topic waiting on it. When an item
passes, covered items are pruned and every waiting topic whose items are all done merges back (its old status, the
repaired subtopics first in its weak list). A wrong review question on a topic skipped by diagnostic reopens it as an
unlinked review item. Everything here is deterministic; the LLM only proposes root causes.
"""
import hashlib
import json
import random
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, jobs, node_flow, questions
from app.agents import assessment, content, path_controller
from app.engine import node_assessment as arules
from app.engine import path_control as rules
from app.engine import placeholder_questions
from app.engine.graph_store import active_curriculum
from app.llm import router
from app.models import Decision, Goal, Node, NodeAttempt, NodeQuestionPool, NodeState, RemedialItem, RemedialLink

PAUSED = "paused"
PREPARING = "Preparing this refresher. This usually takes under a minute."


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _live() -> bool:
    return config.LLM_MODE == "live"


def _digest(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def decide(db: Session, goal_id: int, kind: str, output: dict, source: str = "heuristic", rationale: str = "",
           inputs=None) -> Decision:
    row = Decision(goal_id=goal_id, agent="path_controller", kind=kind, input_digest=_digest(inputs or output),
                   output=output, source=source[:60], rationale=rationale[:1000], accepted=True)
    db.add(row)
    return row


# --- items ---

def open_item(db: Session, goal_id: int, ref: str) -> RemedialItem | None:
    return db.scalar(select(RemedialItem).where(RemedialItem.goal_id == goal_id, RemedialItem.ref == ref,
                                                RemedialItem.status == "open"))


def _ensure_item(db: Session, goal_id: int, spec: dict, topic_title: str, source: str) -> RemedialItem:
    """The open item for this ref (shared), created when missing."""
    item = open_item(db, goal_id, spec["ref"])
    if item is None:
        item = RemedialItem(goal_id=goal_id, ref=spec["ref"], kind=spec["kind"], title=spec["title"][:120],
                            node_key=spec["node_key"], subtopic_key=spec.get("subtopic_key"),
                            lesson=rules.item_lesson(spec, topic_title), why=spec.get("why", "")[:400],
                            status="open", source=source[:40])
        db.add(item)
        db.flush()
    return item


def _link(db: Session, item: RemedialItem, node_id: int, position: int) -> None:
    if db.get(RemedialLink, (item.id, node_id)) is None:
        db.add(RemedialLink(item_id=item.id, node_id=node_id, position=position))


def items_for_node(db: Session, node_id: int, open_only: bool = True) -> list[RemedialItem]:
    q = (select(RemedialItem).join(RemedialLink, RemedialLink.item_id == RemedialItem.id)
         .where(RemedialLink.node_id == node_id).order_by(RemedialLink.position, RemedialItem.id))
    if open_only:
        q = q.where(RemedialItem.status == "open")
    return list(db.scalars(q))


def parents_of(db: Session, item: RemedialItem) -> list[Node]:
    return list(db.scalars(select(Node).join(RemedialLink, RemedialLink.node_id == Node.id)
                           .where(RemedialLink.item_id == item.id).order_by(Node.position)))


def item_brief(item: RemedialItem) -> dict:
    return {"id": item.id, "ref": item.ref, "kind": item.kind, "title": item.title, "why": item.why,
            "status": item.status}


def reviews(db: Session, goal_id: int) -> list[dict]:
    rows = db.scalars(select(RemedialItem).where(RemedialItem.goal_id == goal_id, RemedialItem.kind == "review",
                                                 RemedialItem.status == "open").order_by(RemedialItem.id))
    return [item_brief(r) for r in rows]


def paused_on(db: Session, node_id: int) -> list[dict]:
    return [item_brief(i) for i in items_for_node(db, node_id)]


# --- after a topic test ---

def _earlier_weak(db: Session, goal_id: int, node_id: int, attempt_id: int) -> list[list[str]]:
    rows = db.scalars(select(NodeAttempt).where(NodeAttempt.goal_id == goal_id, NodeAttempt.node_id == node_id,
                                                NodeAttempt.kind == "gate", NodeAttempt.id != attempt_id,
                                                NodeAttempt.submitted_at.is_not(None)))
    return [[k for k, s in (a.per_subtopic or {}).items() if s < config.REMEDIAL_WEAK_BELOW]
            for a in rows if a.outcome not in arules.DONE]


def _wrong_stems(attempt: NodeAttempt, graded: dict) -> list[str]:
    stems = {q["id"]: q["question"] for q in attempt.questions}
    return [stems[r["question_id"]] for r in graded["per_question"] if not r["correct"] and not r["review"]]


def after_gate(db: Session, goal: Goal, topic: dict, state: NodeState, tops: list[dict],
               states: dict[str, NodeState], attempt: NodeAttempt, graded: dict, passed: bool) -> dict:
    """Apply the Path Controller after a topic test. Flushes; the caller commits."""
    titles = {t["key"]: t["title"] for t in tops}
    gaps = rules.detect_gaps(graded["score"], graded["per_subtopic"], graded["review"], topic["prereqs"],
                             _earlier_weak(db, goal.id, topic["id"], attempt.id))
    action = rules.choose_action(passed, gaps)
    out = {"action": action, "branch": [], "learner_note": "", "merged": [], "pruned": []}
    review = graded["review"]
    if review and not review["correct"] and review.get("node_key") in states \
            and states[review["node_key"]].status == "skipped" and action != "branch_prereq":
        _reopen(db, goal, review["node_key"], titles)
    inputs = {"node": topic["key"], "per_subtopic": graded["per_subtopic"], "review": review, "action": action}
    if passed:
        out["pruned"], out["merged"] = settle(db, goal, passed_node=topic["key"])
        return out
    if action in ("retry", "retry_with_focus"):
        decide(db, goal.id, action, {"node": topic["key"], "weak_subtopics": gaps["weak_subtopics"]},
               rationale="Near miss: try again." if action == "retry" else
               "First failure: the lessons for your weak subtopics are listed again.", inputs=inputs)
        return out
    fallback = rules.heuristic_items(action, gaps, topic, titles)
    cands = rules.candidates(topic, topic["prereqs"], titles, sorted(set(gaps["weak_subtopics"]) | set(gaps["repeated"])))
    with router.log_to(db, goal.id):  # synchronous inside the submit: log the call here (rule 3)
        res = path_controller.diagnose(topic, graded["per_subtopic"], _wrong_stems(attempt, graded), cands,
                                       questions.level_of(goal.profile), fallback, mode="live" if _live() else "mock")
    if not res.data["items"]:  # nothing to branch on after all
        decide(db, goal.id, "retry_with_focus", {"node": topic["key"]}, rationale="No root cause found.",
               inputs=inputs)
        out["action"] = "retry_with_focus"
        return out
    made = []
    for pos, spec in enumerate(res.data["items"]):
        item = _ensure_item(db, goal.id, spec, topic["title"], res.source)
        _link(db, item, topic["id"], pos)
        made.append(item)
    state.paused_from = state.status if state.status in arules.LEARNING else "open"
    state.status, state.updated_at = PAUSED, _now()
    decide(db, goal.id, action, {"node": topic["key"], "items": [i.ref for i in made]}, res.source, res.rationale,
           inputs=inputs)
    db.flush()
    out["branch"] = [item_brief(i) for i in made]
    out["learner_note"] = res.data["learner_note"] or ("Fix these first, then come back to this topic: "
                                                       + ", ".join(i.title for i in made) + ".")
    return out


def _reopen(db: Session, goal: Goal, key: str, titles: dict[str, str]) -> None:
    """A skipped topic whose review question was wrong comes back as a review item (nothing is paused)."""
    if open_item(db, goal.id, rules.node_ref(key)) is not None:
        return
    spec = {"ref": rules.node_ref(key), "kind": "review", "title": titles.get(key, key), "node_key": key,
            "subtopic_key": None, "why": "You tested out of this topic but missed its review question."}
    _ensure_item(db, goal.id, spec, titles.get(key, key), "heuristic")
    decide(db, goal.id, "reopen", {"node": key}, rationale=spec["why"])


# --- merge and prune ---

def settle(db: Session, goal: Goal, passed_refs: list[str] = (), passed_node: str | None = None) -> tuple[list, list]:
    """Prune open items covered by what was just passed, then merge every paused topic whose items are all done.
    Returns (pruned item briefs, merged topics [{id, key, title}])."""
    pruned = []
    covered = set(passed_refs)
    nodes = {k for k in [passed_node] if k} | {r[5:] for r in passed_refs if r.startswith("node:")}
    for item in db.scalars(select(RemedialItem).where(RemedialItem.goal_id == goal.id, RemedialItem.status == "open")):
        if item.ref in covered or (item.node_key in nodes and item.kind in ("prereq", "subtopic", "review")):
            item.status, item.resolved_at = "pruned", _now()
            decide(db, goal.id, "prune", {"ref": item.ref}, rationale="Mastered another way.")
            pruned.append(item_brief(item))
    db.flush()
    merged = []
    cur = active_curriculum(db, goal.id)
    for st in db.scalars(select(NodeState).where(NodeState.goal_id == goal.id, NodeState.status == PAUSED)):
        node = db.get(Node, st.node_id)
        if node is None or node.curriculum_id != cur.id:
            continue
        linked = items_for_node(db, node.id, open_only=False)
        if not rules.merge_ready([i.status for i in linked]):
            continue
        repaired = [i.subtopic_key for i in linked if i.kind == "subtopic" and i.subtopic_key]
        st.status, st.paused_from = st.paused_from or "open", None
        st.weak_subtopics = list(dict.fromkeys(repaired + list(st.weak_subtopics or [])))
        st.updated_at = _now()
        decide(db, goal.id, "merge", {"node": node.key}, rationale="Every refresher is done: back to the topic.")
        merged.append({"id": node.id, "key": node.key, "title": node.title})
    db.flush()
    return pruned, merged


# --- serving an item ---

def _anchor(db: Session, goal: Goal, item: RemedialItem) -> Node | None:
    """The node a branch attempt is recorded on: the first waiting topic, else the reviewed topic."""
    parents = parents_of(db, item)
    if parents:
        return parents[0]
    cur = active_curriculum(db, goal.id)
    return db.scalar(select(Node).where(Node.curriculum_id == cur.id, Node.key == item.node_key)) if cur else None


def _scope(db: Session, goal: Goal) -> str:
    return assessment.scope_for(goal, active_curriculum(db, goal.id))


def _pool(db: Session, goal: Goal, item: RemedialItem) -> list[dict]:
    template = None if item.kind == "new" else node_flow._template(goal)
    pool, _ = assessment.pool_for(db, _scope(db, goal), template, item.node_key, questions.level_of(goal.profile))
    if not pool and not _live():  # mock mode: placeholder questions keep the refresher playable
        pool = placeholder_questions.for_topic(_lesson_topic(item))
    return pool


def _lesson_topic(item: RemedialItem) -> dict:
    return {"key": item.node_key, "title": item.title, "summary": item.why,
            "subtopics": [{"key": item.subtopic_key or "s0", "title": item.title}]}


def _job(db: Session, goal: Goal, item: RemedialItem):
    level = questions.level_of(goal.profile)
    return jobs.enqueue_next(db, "build_branch_item", f"build_branch_item:{item.id}:{level}", goal.id,
                             {"item_id": item.id, "level": level})


def _ready_live(db: Session, goal: Goal, item: RemedialItem) -> bool:
    level = questions.level_of(goal.profile)
    has_lesson = content.latest(db, _scope(db, goal), item.node_key, item.lesson["key"], level) is not None
    has_pool = item.kind != "new" or db.get(NodeQuestionPool, (_scope(db, goal), item.node_key, level)) is not None
    return has_lesson and has_pool


def item_out(db: Session, goal: Goal, item: RemedialItem) -> tuple[dict, list[int]]:
    parents = [{"id": n.id, "key": n.key, "title": n.title} for n in parents_of(db, item)]
    base = {**item_brief(item), "lesson_done": item.lesson_done, "parents": parents, "source": item.source,
            "can_test": item.status == "open" and item.lesson_done}
    level = questions.level_of(goal.profile)
    if not _live():
        lesson = content.get_lesson(db, _scope(db, goal), _lesson_topic(item), item.lesson, level, mode="mock")
        return {**base, "lesson": {"status": "ready", **lesson}}, []
    if not _ready_live(db, goal, item):
        job = _job(db, goal, item)
        db.commit()
        if job.status in jobs.ACTIVE:
            return {**base, "can_test": False, "lesson": {"status": "preparing", "job_id": job.id,
                                                          "message": PREPARING}}, [job.id]
        # built already, but no lesson was stored: the template (never a second synchronous LLM call)
        lesson = content.payload(content.template_lesson(_lesson_topic(item), item.lesson), [], False, "template",
                                 item.lesson)
        return {**base, "lesson": {"status": "ready", **lesson}}, []
    lesson = content.get_lesson(db, _scope(db, goal), _lesson_topic(item), item.lesson, level, mode="live")
    return {**base, "lesson": {"status": "ready", **lesson}}, []


def lesson_done(db: Session, item: RemedialItem) -> None:
    if item.status != "open":
        raise node_flow.FlowError("This refresher is already finished.")
    item.lesson_done = True
    db.commit()


def _latest(db: Session, item: RemedialItem) -> NodeAttempt | None:
    return db.scalar(select(NodeAttempt).where(NodeAttempt.remedial_item_id == item.id)
                     .order_by(NodeAttempt.id.desc()).limit(1))


def start_test(db: Session, goal: Goal, item: RemedialItem, rng: random.Random | None = None) -> dict:
    if item.status != "open":
        raise node_flow.FlowError("This refresher is already finished.")
    if not item.lesson_done:
        raise node_flow.FlowError("Read the refresher first, then take its short test.")
    pool = _pool(db, goal, item)
    if not pool:
        if not _live():
            raise node_flow.FlowError(node_flow.NEEDS_LIVE)
        job = _job(db, goal, item)
        db.commit()
        return {"status": "preparing", "job_id": job.id if job.status in jobs.ACTIVE else None, "message": PREPARING}
    anchor = _anchor(db, goal, item)
    seen = {q["id"] for a in db.scalars(select(NodeAttempt).where(NodeAttempt.remedial_item_id == item.id))
            for q in a.questions}
    sub = item.subtopic_key if item.kind == "subtopic" else None
    qs = rules.build_branch_test(pool, sub, seen, rng or random.Random())
    attempt = NodeAttempt(goal_id=goal.id, node_id=anchor.id, kind="branch", remedial_item_id=item.id, questions=qs)
    db.add(attempt)
    db.commit()
    return {"attempt_id": attempt.id, "kind": "branch",
            "questions": arules.client_view(qs, {sub or "": item.title} if sub else {})}


def submit_test(db: Session, goal: Goal, item: RemedialItem, attempt_id: int, responses: dict[str, int]) -> dict:
    attempt = db.get(NodeAttempt, attempt_id)
    if attempt is None or attempt.remedial_item_id != item.id or attempt.goal_id != goal.id:
        raise LookupError("attempt not found")
    if attempt.submitted_at is not None or _latest(db, item).id != attempt.id:
        raise node_flow.FlowError("This test was already submitted or replaced by a newer one. Start a new one.")
    if item.status != "open":
        raise node_flow.FlowError("This refresher is already finished.")
    graded = arules.grade_node(attempt.questions, {k: v for k, v in responses.items() if isinstance(v, int)})
    passed = graded["score"] >= config.PASS_OVERALL
    attempt.responses, attempt.score, attempt.per_subtopic = responses, graded["score"], graded["per_subtopic"]
    attempt.outcome, attempt.submitted_at = ("passed" if passed else "failed"), _now()
    pruned, merged = [], []
    if passed:
        item.status, item.resolved_at = "passed", _now()
        db.flush()
        pruned, merged = settle(db, goal, passed_refs=[item.ref])
    else:
        fails = sum(1 for a in db.scalars(select(NodeAttempt).where(NodeAttempt.remedial_item_id == item.id))
                    if a.outcome == "failed")
        if fails == config.BRANCH_STRUGGLE_TRIES:
            decide(db, goal.id, "struggling", {"ref": item.ref, "tries": fails},
                   rationale=f"{fails} failed tries on {item.title}.")
    _, _, unlocked = node_flow.ensure_states(db, goal)
    job_ids = node_flow.queue_question_jobs(db, goal, unlocked)
    db.commit()
    return {"kind": "branch", "passed": passed, "score": graded["score"], "per_question": graded["per_question"],
            "item": item_brief(item), "merged": merged, "pruned": pruned, "job_ids": job_ids}


# --- job handler (agents/orchestrator.py) ---

def build_item_job(db: Session, item_id: int, level: str) -> None:
    """Live: the item's lesson (Content Agent) and, for a new micro-concept, its question pool. An item without
    questions cannot be passed: it is pruned so its topics can merge."""
    item = db.get(RemedialItem, item_id)
    if item is None or item.status != "open":
        return
    goal = db.get(Goal, item.goal_id)
    scope = _scope(db, goal)
    content.get_lesson(db, scope, _lesson_topic(item), item.lesson, level, mode="live")
    if item.kind == "new" and assessment.warm_pool(db, scope, _lesson_topic(item), level) == "failed":
        item.status, item.resolved_at = "pruned", _now()
        decide(db, goal.id, "prune", {"ref": item.ref}, rationale="No questions could be prepared for it.")
        settle(db, goal)
        db.commit()
