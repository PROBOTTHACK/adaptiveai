"""Roadmap topic flow (M6): DB glue between the API, the pure rules (`engine/node_assessment.py`) and question pools
(`agents/assessment.py`). Python decides every status change; answers stay server-side until a submit.
"""
import random
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, jobs, questions, role_packs
from app.agents import assessment
from app.engine import node_assessment as rules
from app.engine import placeholder_questions
from app.engine.graph_store import GraphView, active_curriculum
from app.engine.curriculum import slugify
from app.models import Certificate, Curriculum, Goal, Node, NodeAttempt, NodeState, Subtopic

NEEDS_LIVE = "Tests for this roadmap need live mode (LLM_MODE=live): no hand-written questions exist for it yet."
PREPARING = "Preparing your questions. This usually takes under a minute."


class FlowError(Exception):
    """A request the current state doesn't allow (the API answers 409 with this message)."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def topics(db: Session, cur: Curriculum) -> list[dict]:
    """The curriculum's topics as rule dicts, in roadmap order, with node ids."""
    nodes = list(db.scalars(select(Node).where(Node.curriculum_id == cur.id).order_by(Node.position)))
    subs: dict[int, list[dict]] = {n.id: [] for n in nodes}
    for s in db.scalars(select(Subtopic).where(Subtopic.node_id.in_(subs)).order_by(Subtopic.position)):
        subs[s.node_id].append({"key": s.key, "title": s.title})
    view = GraphView(db, cur.goal_id)
    return [{"id": n.id, "key": n.key, "title": n.title, "summary": n.summary, "kind": n.kind, "priority": n.priority,
             "est_hours": n.est_hours, "prereqs": view.prereqs(n.key), "subtopics": subs[n.id],
             "week_start": n.week_start, "week_end": n.week_end, "evidence": n.evidence or {}} for n in nodes]


def ensure_states(db: Session, goal: Goal) -> tuple[list[dict], dict[str, NodeState], list[str]]:
    """Create missing NodeState rows for the active curriculum and apply unlocks. Flushes.
    Returns (topics, {key: state}, keys unlocked now)."""
    cur = active_curriculum(db, goal.id)
    if cur is None:
        return [], {}, []
    tops = topics(db, cur)
    rows = {s.node_id: s for s in db.scalars(select(NodeState).where(NodeState.goal_id == goal.id))}
    by_key: dict[str, NodeState] = {}
    for t in tops:
        row = rows.get(t["id"])
        if row is None:
            row = NodeState(goal_id=goal.id, node_id=t["id"], status="locked", weak_subtopics=[])
            db.add(row)
        by_key[t["key"]] = row
    statuses, unlocked = rules.refresh_unlocks(tops, {k: s.status for k, s in by_key.items()})
    for k in unlocked:
        by_key[k].status, by_key[k].updated_at = statuses[k], _now()
    db.flush()
    return tops, by_key, unlocked


def db_curriculum(db: Session, node: Node) -> Curriculum:
    return db.get(Curriculum, node.curriculum_id)


def topic_for(db: Session, node: Node) -> tuple[Goal, Curriculum, dict, NodeState, list[dict], dict[str, NodeState]]:
    cur = db.get(Curriculum, node.curriculum_id)
    goal = db.get(Goal, cur.goal_id)
    tops, states, _ = ensure_states(db, goal)
    topic = next(t for t in tops if t["id"] == node.id)
    return goal, cur, topic, states[topic["key"]], tops, states


def _template(goal: Goal) -> str | None:
    """Where hand-made questions come from: a hand-written node bank, or the goal's role pack (`learned:<name>`)."""
    if goal.cluster_id in assessment.bank_templates() or role_packs.name_of(goal.cluster_id):
        return goal.cluster_id
    return None


def _pool(db: Session, goal: Goal, cur: Curriculum, topic: dict) -> tuple[list[dict], str]:
    """Stored pool -> hand-written / role-pack bank -> (mock mode only) placeholder questions -> nothing."""
    pool, source = assessment.pool_for(db, assessment.scope_for(goal, cur), _template(goal), topic["key"],
                                       questions.level_of(goal.profile))
    if not pool and config.LLM_MODE != "live" and topic.get("kind") != "project":
        return placeholder_questions.for_topic(topic), placeholder_questions.SOURCE
    return pool, source


def queue_question_jobs(db: Session, goal: Goal, keys: list[str]) -> list[int]:
    """Live mode: queue pool builds for these topics when they have no questions yet (lazy, FULL_SPEC section 9)."""
    if config.LLM_MODE != "live" or not keys:
        return []
    cur = active_curriculum(db, goal.id)
    level, scope = questions.level_of(goal.profile), assessment.scope_for(goal, cur)
    out = []
    for t in topics(db, cur):
        if t["key"] in keys and t["kind"] != "project" and not _pool(db, goal, cur, t)[0]:
            job = jobs.enqueue_next(db, "build_questions", f"build_questions:{scope}:{t['key']}:{level}", goal.id,
                                    {"node_id": t["id"], "scope": scope, "level": level})
            if job.status in jobs.ACTIVE:
                out.append(job.id)
    return out


def _latest(db: Session, goal_id: int, node_id: int, kind: str) -> NodeAttempt | None:
    return db.scalar(select(NodeAttempt).where(NodeAttempt.goal_id == goal_id, NodeAttempt.node_id == node_id,
                                               NodeAttempt.kind == kind).order_by(NodeAttempt.id.desc()).limit(1))


def _titles(topic: dict) -> dict[str, str]:
    return {s["key"]: s["title"] for s in topic["subtopics"]}


def start(db: Session, node: Node, kind: str, rng: random.Random | None = None) -> dict:
    """Start a diagnostic or gate test: {attempt_id, kind, questions (no answers)} or {status: preparing, job_id}."""
    goal, cur, topic, state, tops, states = topic_for(db, node)
    if topic["kind"] == "project":
        raise FlowError("Projects have no test: mark the project done when you've built it.")
    if kind == "diagnostic" and state.status != "pending_diagnostic":
        raise FlowError("The diagnostic is only available before you start a topic.")
    if kind == "gate" and state.status == "paused":
        raise FlowError("Finish the refreshers for this topic first, then retake its test.")
    if kind == "gate" and state.status not in rules.LEARNING:
        raise FlowError("The topic test opens once you've started learning this topic.")
    if kind == "gate":
        from app import lesson_flow
        ready, why = lesson_flow.gate_ready(db, goal, topic, state)
        if not ready:
            raise FlowError(why)
    pool, source = _pool(db, goal, cur, topic)
    if not pool:
        if config.LLM_MODE != "live":
            raise FlowError(NEEDS_LIVE)
        job_ids = queue_question_jobs(db, goal, [topic["key"]])
        db.commit()
        return {"status": "preparing", "job_id": job_ids[0] if job_ids else None, "message": PREPARING}
    rng = rng or random.Random()
    keys = [s["key"] for s in topic["subtopics"]]
    hard = False
    if kind == "diagnostic":
        hard = hard_next(db, goal)
        qs = rules.build_diagnostic(pool, keys, rng, hard=hard)
        if hard:
            _log_hard_pool(db, goal, topic, pool)
    else:
        seen = {q["id"] for a in db.scalars(select(NodeAttempt).where(NodeAttempt.goal_id == goal.id,
                                                                       NodeAttempt.node_id == node.id))
                for q in a.questions}
        qs = rules.build_gate(pool, state.weak_subtopics or [], seen, rng, _review_question(db, goal, cur, tops,
                                                                                            states, topic, rng))
    attempt = NodeAttempt(goal_id=goal.id, node_id=node.id, kind=kind, questions=qs)
    db.add(attempt)
    db.commit()
    return {"attempt_id": attempt.id, "kind": kind, "questions": rules.client_view(qs, _titles(topic)),
            "placeholder": source == placeholder_questions.SOURCE, "hard": hard,
            "hard_note": HARD_NOTE if hard else ""}


HARD_NOTE = ("You tested out of 3 topics in a row, so this diagnostic uses harder questions first. Pass it and you "
             "skip the topic as usual.")


def hard_next(db: Session, goal: Goal) -> bool:
    """Anti-gaming (FULL_SPEC 3): the goal's last HARD_STREAK submitted diagnostics all ended `skipped`."""
    outcomes = list(db.scalars(select(NodeAttempt.outcome).where(
        NodeAttempt.goal_id == goal.id, NodeAttempt.kind == "diagnostic", NodeAttempt.submitted_at.is_not(None))
        .order_by(NodeAttempt.submitted_at.desc(), NodeAttempt.id.desc()).limit(rules.HARD_STREAK)))
    return rules.hard_mode(outcomes)


def _log_hard_pool(db: Session, goal: Goal, topic: dict, pool: list[dict]) -> None:
    """One `hard_pool` decision per topic (a restarted diagnostic doesn't add another)."""
    from app import branch_flow
    from app.models import Decision
    rows = db.scalars(select(Decision).where(Decision.goal_id == goal.id, Decision.kind == "hard_pool"))
    if any((d.output or {}).get("node") == topic["key"] for d in rows):
        return
    n_hard = sum(1 for q in pool if rules.difficulty_of(q) == "hard")
    why = (f"{rules.HARD_STREAK} topics tested out in a row: {n_hard} hard questions of this topic come first."
           if n_hard else f"{rules.HARD_STREAK} topics tested out in a row, but this topic has no hard questions yet, "
                          "so the usual mix was used.")
    row = branch_flow.decide(db, goal.id, "hard_pool", {"node": topic["key"], "streak": rules.HARD_STREAK,
                                                        "hard_questions": n_hard}, source="rule", rationale=why)
    row.agent = "assessment"


def _review_question(db, goal, cur, tops, states, topic, rng) -> dict | None:
    """One question from an earlier passed/skipped topic (spaced review), if any has questions: a direct prerequisite
    when possible (M8a: a wrong answer there points the Path Controller at that prerequisite)."""
    earlier = [t for t in tops if t["kind"] != "project" and t["key"] != topic["key"]
               and states[t["key"]].status in rules.DONE]
    rng.shuffle(earlier)
    earlier.sort(key=lambda t: t["key"] not in topic["prereqs"])
    for t in earlier:
        pool, _ = _pool(db, goal, cur, t)
        if pool:
            q = rng.choice(pool)
            return {**q, "id": f"review:{q['id']}", "node_key": t["key"]}
    return None


def submit(db: Session, node: Node, kind: str, attempt_id: int, responses: dict[str, int]) -> dict:
    """Grade the newest attempt and apply the outcome. Returns the result with answers + explanations."""
    goal, cur, topic, state, tops, states = topic_for(db, node)
    attempt = db.get(NodeAttempt, attempt_id)
    if attempt is None or attempt.node_id != node.id or attempt.kind != kind or attempt.goal_id != goal.id:
        raise LookupError("attempt not found")
    latest = _latest(db, goal.id, node.id, kind)
    if attempt.submitted_at is not None or latest.id != attempt.id:
        raise FlowError("This test was already submitted or replaced by a newer one. Start a new one.")
    expected = state.status == "pending_diagnostic" if kind == "diagnostic" else state.status in rules.LEARNING
    if not expected:
        raise FlowError("This topic has moved on since the test started. Start a new one.")
    graded = rules.grade_node(attempt.questions, {k: v for k, v in responses.items() if isinstance(v, int)})
    if kind == "diagnostic":
        outcome, weak = rules.diagnostic_outcome(graded["score"], graded["per_subtopic"])
    else:
        outcome, weak = rules.gate_outcome(graded["score"], graded["per_subtopic"], state.status)
    attempt.responses, attempt.score, attempt.per_subtopic = responses, graded["score"], graded["per_subtopic"]
    attempt.outcome, attempt.review, attempt.submitted_at = outcome, graded["review"], _now()
    state.status, state.weak_subtopics, state.updated_at = outcome, weak, _now()
    db.flush()
    path = {"action": None, "branch": [], "learner_note": "", "merged": [], "pruned": []}
    if kind == "gate":
        from app import branch_flow
        path = branch_flow.after_gate(db, goal, topic, state, tops, states, attempt, graded, outcome in rules.DONE)
    _, _, unlocked = ensure_states(db, goal)
    job_ids = queue_question_jobs(db, goal, unlocked)
    if outcome in rules.LEARNING and kind == "diagnostic":
        from app import lesson_flow
        job_ids += lesson_flow.queue_syllabus(db, goal, topic)
    certificates = finish_if_complete(db, goal, tops, states)
    db.commit()
    titles = _titles(topic)
    return {"kind": kind, "outcome": outcome, "score": graded["score"], "passed": outcome in rules.DONE,
            "per_subtopic": [{"key": k, "title": titles.get(k, k), "score": s}
                             for k, s in graded["per_subtopic"].items()],
            "weak_subtopics": [{"key": k, "title": titles.get(k, k)} for k in weak],
            "per_question": graded["per_question"], "review": graded["review"],
            "unlocked": unlocked, "job_ids": job_ids, **path, "new_certificates": certificates,
            "goal_complete": rules.goal_complete(tops, {k: s.status for k, s in states.items()})}


def certificate_cluster(db: Session, goal: Goal) -> tuple[str, str]:
    """(role title, certificate cluster id) of a roadmap: one certificate per learner and role."""
    cur = active_curriculum(db, goal.id)
    role = (cur.role if cur else "") or (goal.parsed or {}).get("role") or goal.goal_text or "Roadmap"
    return role, f"roadmap:{slugify(role)}"[:40]


def finish_if_complete(db: Session, goal: Goal, tops: list[dict], states: dict[str, NodeState]) -> list[Certificate]:
    """Every must-have topic passed or skipped -> the goal is completed and the learner gets one certificate per role
    (Python decides, never an LLM). Returns the certificates issued now."""
    if not rules.goal_complete(tops, {k: s.status for k, s in states.items()}):
        return []
    goal.status = "completed"
    role, cluster = certificate_cluster(db, goal)
    if db.scalar(select(Certificate).where(Certificate.user_id == goal.user_id, Certificate.cluster_id == cluster)):
        return []
    cert = Certificate(user_id=goal.user_id, goal_id=goal.id, cluster_id=cluster, title=role[:120],
                       public_id=uuid.uuid4().hex[:16])
    db.add(cert)
    db.flush()
    return [cert]


def learn(db: Session, node: Node) -> list[int]:
    """Skip the diagnostic and open the whole topic. Returns job ids to run (live: the syllabus build)."""
    from app import lesson_flow
    goal, _, topic, state, _, _ = topic_for(db, node)
    if state.status != "pending_diagnostic":
        raise FlowError("Only a topic waiting for its diagnostic can be opened this way.")
    state.status, state.weak_subtopics, state.updated_at = "open", [], _now()
    db.commit()
    return lesson_flow.queue_syllabus(db, goal, topic)


def complete_project(db: Session, node: Node) -> dict:
    goal, _, topic, state, _, _ = topic_for(db, node)
    if topic["kind"] != "project" or state.status != "open":
        raise FlowError("Only an open project can be marked done.")
    state.status, state.updated_at = "passed", _now()
    db.flush()
    tops, states, unlocked = ensure_states(db, goal)
    job_ids = queue_question_jobs(db, goal, unlocked)
    certificates = finish_if_complete(db, goal, tops, states)
    db.commit()
    return {"unlocked": unlocked, "job_ids": job_ids, "new_certificates": certificates,
            "goal_complete": rules.goal_complete(tops, {k: s.status for k, s in states.items()})}


def node_out(db: Session, node: Node) -> dict:
    from app import branch_flow, lesson_flow
    goal, cur, topic, state, tops, states = topic_for(db, node)
    lessons = lesson_flow.counts(db, goal, topic, state)
    gate_ready, gate_note = lesson_flow.gate_ready(db, goal, topic, state) if lessons else (False, "")
    db.commit()
    titles = {t["key"]: t["title"] for t in tops}
    last = {k: _latest(db, goal.id, node.id, k) for k in ("diagnostic", "gate")}
    pool, source = _pool(db, goal, cur, topic) if topic["kind"] != "project" else ([], "none")
    has_questions = bool(pool)
    return {"id": node.id, "goal_id": goal.id, "key": topic["key"], "title": topic["title"],
            "summary": topic["summary"], "kind": topic["kind"], "priority": topic["priority"],
            "status": state.status, "subtopics": topic["subtopics"],
            "weak_subtopics": [{"key": k, "title": _titles(topic).get(k, k)} for k in state.weak_subtopics or []],
            "prereqs": [{"key": p, "title": titles.get(p, p), "status": states[p].status}
                        for p in topic["prereqs"] if p in states],
            "can_diagnose": state.status == "pending_diagnostic" and topic["kind"] != "project",
            "hard_next": state.status == "pending_diagnostic" and topic["kind"] != "project" and hard_next(db, goal),
            "paused_on": branch_flow.paused_on(db, node.id),
            "can_gate": state.status in rules.LEARNING and topic["kind"] != "project" and gate_ready,
            "gate_note": gate_note, "lessons": lessons,
            "goal_complete": rules.goal_complete(tops, {k: s.status for k, s in states.items()}),
            "has_questions": has_questions, "placeholder": source == placeholder_questions.SOURCE, "needs_live": not has_questions and config.LLM_MODE != "live"
            and topic["kind"] != "project",
            "last": {k: ({"score": a.score, "outcome": a.outcome} if a and a.submitted_at else None)
                     for k, a in last.items()}}


def progress(tops: list[dict], states: dict[str, NodeState]) -> dict:
    statuses = {k: s.status for k, s in states.items()}
    return {"done": sum(1 for s in statuses.values() if s in rules.DONE), "total": len(tops),
            "complete": rules.goal_complete(tops, statuses)}
