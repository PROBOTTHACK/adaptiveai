"""All HTTP endpoints (SPEC section 6). Thin layer: validation + ownership, then engine calls."""
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from datetime import date

from app import jobs, llm, node_flow, planner, questions, roadmap_path
from app.agents import curriculum as curriculum_agent
from app.agents import orchestrator
from app.llm import router as llm_router
from app.db import get_db
from app.engine import graph
from app.engine.branching import submit_attempt
from app.engine.graph_store import GraphView, active_curriculum, store_plan, view_for_goal
from app.engine.pacing import goal_pacing
from app.engine.path_builder import create_goal, submit_diagnostic
from app.engine.test_builder import start_attempt, strip_answers
from app.models import Branch, Certificate, Goal, Job, Mastery, Node, PathItem, Subtopic, TestAttempt, User
from app.schemas import DiagnosticIn, GoalIn, LoginIn, SubmitIn
from app.services.certificate import render_pdf, verify_url

router = APIRouter()


def current_user(x_user_id: int = Header(...), db: Session = Depends(get_db)) -> User:
    user = db.get(User, x_user_id)
    if user is None:
        raise HTTPException(401, "unknown user; log in again")
    return user


def _own_goal(db: Session, goal_id: int, user: User) -> Goal:
    goal = db.get(Goal, goal_id)
    if goal is None or goal.user_id != user.id:
        raise HTTPException(404, "goal not found")
    return goal


def _own_item(db: Session, item_id: int, user: User) -> PathItem:
    item = db.get(PathItem, item_id)
    if item is None:
        raise HTTPException(404, "item not found")
    _own_goal(db, item.goal_id, user)
    return item


def goal_out(g: Goal) -> dict:
    if g.kind == "roadmap":
        name = (g.parsed or {}).get("role") or g.goal_text
    else:
        name = graph.clusters()[g.cluster_id]["name"]
    return {"id": g.id, "kind": g.kind, "cluster_id": g.cluster_id, "cluster_name": name,
            "goal_text": g.goal_text, "horizon_weeks": g.horizon_weeks, "curriculum_status": g.curriculum_status,
            "deadline": g.deadline.isoformat(), "weekly_hours": g.weekly_hours, "status": g.status,
            "diagnostic_done": g.diagnostic_done, "level": questions.level_of(g.profile),
            "plan_source": g.plan_source, "plan_rationale": g.plan_rationale}


def _track_goal(goal: Goal) -> Goal:
    if goal.kind == "roadmap":
        raise HTTPException(409, "This goal is a roadmap: lessons and tests for it are not available yet.")
    return goal


def _evidence_out(e: dict | None) -> dict | None:
    """Counts and up to 3 source urls; None when there is no evidence."""
    if not e or not e.get("of"):
        return None
    return {"mentioned_in": int(e.get("mentioned_in", 0)), "of": int(e["of"]), "sources": list(e.get("sources", []))[:3]}


def curriculum_out(db: Session, goal: Goal) -> dict:
    """The goal's active curriculum as a weekly roadmap (no answers, no internal evidence beyond counts). While a
    roadmap is still building, or its build failed: {goal, status, job} without nodes."""
    if goal.kind == "roadmap" and goal.curriculum_status != "ready":
        job = jobs.latest_for_goal(db, goal.id, "build_curriculum")
        return {"goal": goal_out(goal), "status": goal.curriculum_status, "job": jobs.job_out(job) if job else None}
    cur = active_curriculum(db, goal.id) or view_for_goal(db, goal).curriculum
    view = GraphView(db, goal.id)
    nodes = list(db.scalars(select(Node).where(Node.curriculum_id == cur.id).order_by(Node.position)))
    subs: dict[int, list[str]] = {n.id: [] for n in nodes}
    for s in db.scalars(select(Subtopic).where(Subtopic.node_id.in_(subs)).order_by(Subtopic.position)):
        subs[s.node_id].append(s.title)
    states: dict[str, str] = {}
    weak: dict[str, list] = {}
    paused: dict[str, list] = {}
    reviews: list = []
    progress = None
    if goal.kind == "roadmap":
        tops, rows, _ = node_flow.ensure_states(db, goal)  # roadmaps built before M6 get their states here
        db.commit()  # (their questions are prepared when a test starts)
        states = {k: s.status for k, s in rows.items()}
        weak = {k: list(s.weak_subtopics or []) for k, s in rows.items()}
        progress = node_flow.progress(tops, rows)
        from app import branch_flow
        paused = {k: branch_flow.paused_on(db, s.node_id) for k, s in rows.items() if s.status == "paused"}
        reviews = branch_flow.reviews(db, goal.id)
    out = [{"id": n.id, "status": states.get(n.key), "weak_subtopics": weak.get(n.key, []),
            "key": n.key, "title": n.title, "summary": n.summary, "est_hours": n.est_hours, "priority": n.priority,
            "kind": n.kind, "subtopics": subs[n.id], "prereqs": view.prereqs(n.key), "paused_on": paused.get(n.key, []),
            "week_start": n.week_start, "week_end": n.week_end, "evidence": _evidence_out(n.evidence)} for n in nodes]
    last = max((n["week_end"] or 0 for n in out), default=0)
    weeks = [{"week": w, "starts": [n["key"] for n in out if n["week_start"] == w],
              "continues": [n["key"] for n in out if n["week_start"] and n["week_start"] < w <= n["week_end"]]}
             for w in range(1, last + 1)]
    return {"goal": goal_out(goal), "status": "ready", "role": cur.role, "version": cur.version, "source": cur.source,
            "rationale": cur.rationale, "warnings": list(cur.warnings or []),
            "fits": bool((goal.parsed or {}).get("fits", True)),
            "total_hours": round(sum(n["est_hours"] for n in out), 1), "nodes": out, "weeks": weeks,
            "sources": [{"url": x["url"], "title": x["title"]} for x in (cur.sources or [])],
            "evidence_kind": cur.evidence_kind or "none", "progress": progress, "reviews": reviews}


def _queue_build(db: Session, goal: Goal, background: BackgroundTasks, deadline: str | None) -> Job:
    """Queue the goal's next curriculum build (one key per attempt) and run it after the response is sent."""
    attempt = db.scalar(select(func.count()).select_from(Job).where(Job.goal_id == goal.id,
                                                                    Job.type == "build_curriculum")) + 1
    job = jobs.enqueue(db, "build_curriculum", f"build_curriculum:{goal.id}:{attempt}", goal.id,
                       {"deadline": deadline})
    background.add_task(orchestrator.run_job, db.get_bind(), job.id)
    return job


def _new_roadmap_goal(db: Session, user: User, body: GoalIn, background: BackgroundTasks) -> dict:
    """Fast checks now; the Curriculum Architect runs as a background job (`GET /jobs/{id}` shows its progress)."""
    try:
        parsed = curriculum_agent.precheck(body.goal_text, body.deadline)
    except ValueError as e:
        raise HTTPException(422, str(e))
    goal = Goal(user_id=user.id, cluster_id=(parsed["template"] or "custom")[:40],
                deadline=date.fromisoformat(parsed["deadline"]), weekly_hours=body.weekly_hours,
                profile=body.profile.model_dump(), kind="roadmap", goal_text=body.goal_text.strip(),
                parsed={"role": parsed["role"]}, horizon_weeks=parsed["horizon_weeks"], diagnostic=[],
                curriculum_status="building")
    db.add(goal)
    db.flush()
    job = _queue_build(db, goal, background, body.deadline.isoformat() if body.deadline else None)
    db.commit()
    return {"goal": goal_out(goal), "job": jobs.job_out(job)}


def cert_title(c: Certificate) -> str:
    """Roadmap certificates carry their role as title (M8c); track ones are named after their static cluster."""
    return c.title or graph.clusters().get(c.cluster_id, {}).get("name") or c.cluster_id


def cert_out(c: Certificate) -> dict:
    return {"public_id": c.public_id, "cluster_id": c.cluster_id, "goal_id": c.goal_id,
            "cluster_name": cert_title(c), "issued_at": c.issued_at.isoformat(),
            "verify_url": verify_url(c.public_id)}


def _item_out(db: Session, item: PathItem) -> dict:
    """Item with its remediation branches nested under it (branches can nest once more at depth 2)."""
    branches = db.scalars(select(Branch).where(Branch.parent_item_id == item.id).order_by(Branch.id))
    return {"id": item.id, "concept_id": item.concept_id, "title": item.title, "position": item.position,
            "kind": item.kind, "status": item.status, "depth": item.depth,
            "branches": [{"id": b.id, "depth": b.depth, "status": b.status,
                          "items": [_item_out(db, i) for i in db.scalars(
                              select(PathItem).where(PathItem.branch_id == b.id).order_by(PathItem.position))]}
                         for b in branches]}


def _path_out(db: Session, goal: Goal) -> dict:
    main = db.scalars(select(PathItem).where(PathItem.goal_id == goal.id, PathItem.kind == "main")
                      .order_by(PathItem.position))
    gaps, view = [], view_for_goal(db, goal)
    for b in db.scalars(select(Branch).where(Branch.goal_id == goal.id, Branch.status == "active")):
        parent = db.get(PathItem, b.parent_item_id)
        concepts = db.scalars(select(PathItem.concept_id).where(PathItem.branch_id == b.id))
        gaps.append({"branch_id": b.id, "parent_item_id": parent.id, "parent_title": parent.title,
                     "gap_concepts": [view.concept_name(c) for c in concepts]})
    certs = db.scalars(select(Certificate).where(Certificate.user_id == goal.user_id))
    mastery = db.scalars(select(Mastery).where(Mastery.goal_id == goal.id))
    return {"goal": goal_out(goal), "pacing": goal_pacing(db, goal), "items": [_item_out(db, i) for i in main],
            "active_branches": gaps, "certificates": [cert_out(c) for c in certs],
            "mastery": {m.concept_id: {"confidence": m.confidence, "mastered": m.mastered} for m in mastery},
            "graph": roadmap_path.track_graph(db, goal)}


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "name required")
    user = db.scalar(select(User).where(User.name == name))
    if user is None:
        user = User(name=name)
        db.add(user)
        db.commit()
    return {"user_id": user.id, "name": user.name}


@router.get("/clusters")
def list_clusters() -> list[dict]:
    return [{"id": cl["id"], "name": cl["name"],
             "concepts": [{"id": c, "name": graph.concept_name(c)} for c in cl["concepts"]]}
            for cl in graph.clusters().values()]


@router.get("/goals")
def list_goals(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [goal_out(g) for g in db.scalars(select(Goal).where(Goal.user_id == user.id).order_by(Goal.id.desc()))]


@router.post("/goals")
def new_goal(body: GoalIn, background: BackgroundTasks, user: User = Depends(current_user),
             db: Session = Depends(get_db)) -> dict:
    if body.goal_text is not None:
        return _new_roadmap_goal(db, user, body, background)
    try:
        profile = body.profile.model_dump()
        goal = create_goal(db, user.id, body.cluster_id, body.deadline, body.weekly_hours, profile=profile,
                           pool=questions.pool_for(db, questions.level_of(profile)))
    except ValueError as e:
        raise HTTPException(422, str(e))
    db.commit()
    return {"goal": goal_out(goal), "diagnostic": strip_answers(goal.diagnostic)}


@router.post("/goals/{goal_id}/diagnostic")
def diagnostic(goal_id: int, body: DiagnosticIn, user: User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    goal = _track_goal(_own_goal(db, goal_id, user))
    try:
        with llm_router.log_to(db, goal.id):  # the planner's agent_runs row commits with the request
            confidences = submit_diagnostic(db, goal, body.answers, planner.propose_path)
    except ValueError as e:
        raise HTTPException(409, str(e))
    db.commit()
    return {"confidences": confidences, "path": _path_out(db, goal)}


@router.get("/goals/{goal_id}/path")
def get_path(goal_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """The learning path for the dashboard, knowledge map and route: a MERN track's items, or (M8c) a roadmap's
    topics and refreshers in the same shape, both with the goal's own `graph`."""
    goal = _own_goal(db, goal_id, user)
    if goal.kind == "roadmap":
        if goal.curriculum_status != "ready":
            raise HTTPException(409, "This roadmap is still being built.")
        return roadmap_path.path_out(db, goal, goal_out, cert_out)
    return _path_out(db, goal)


@router.get("/goals/{goal_id}/curriculum")
def get_curriculum(goal_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return curriculum_out(db, _own_goal(db, goal_id, user))


@router.post("/goals/{goal_id}/curriculum/rebuild")
def rebuild_curriculum(goal_id: int, background: BackgroundTasks, user: User = Depends(current_user),
                       db: Session = Depends(get_db)) -> dict:
    """Try a failed roadmap build again. A build in progress is returned as is; a built roadmap is not rebuilt (M8's
    re-plan does that)."""
    goal = _own_goal(db, goal_id, user)
    if goal.kind != "roadmap" or goal.curriculum_status == "ready":
        raise HTTPException(409, "This roadmap is already built.")
    job = jobs.latest_for_goal(db, goal.id, "build_curriculum")
    if goal.curriculum_status != "building" or job is None or job.status not in jobs.ACTIVE:
        goal.curriculum_status = "building"
        job = _queue_build(db, goal, background, (job.payload if job else {}).get("deadline"))
        db.commit()
    return {"goal": goal_out(goal), "job": jobs.job_out(job)}


@router.get("/jobs/{job_id}")
def get_job(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    job = db.get(Job, job_id)
    if job is None or job.goal_id is None:
        raise HTTPException(404, "job not found")
    _own_goal(db, job.goal_id, user)
    return jobs.job_out(job)


@router.get("/items/{item_id}/module")
def module(item_id: int, background: BackgroundTasks, user: User = Depends(current_user),
           db: Session = Depends(get_db)) -> dict:
    item = _own_item(db, item_id, user)
    lesson, served_by = llm.get_lesson(db, item.concept_id)
    # Prepare this concept's question pool while the learner reads (live only; never delays this response).
    background.add_task(questions.warm_pool_task, db.get_bind(), item.concept_id,
                        questions.level_of(db.get(Goal, item.goal_id).profile))
    name = view_for_goal(db, item.goal_id).concept_name(item.concept_id)
    return {"item": _item_out(db, item), "lesson": lesson, "served_by": served_by,
            "video_url": "https://www.youtube.com/results?search_query=" + name.replace(" ", "+") + "+tutorial"}


@router.post("/items/{item_id}/test/start")
def test_start(item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    item = _own_item(db, item_id, user)
    try:
        level = questions.level_of(db.get(Goal, item.goal_id).profile)
        attempt = start_attempt(db, item, pool=questions.pool_for(db, level))
    except ValueError as e:
        raise HTTPException(409, str(e))
    db.commit()
    return {"attempt_id": attempt.id, "questions": strip_answers(attempt.questions)}


@router.post("/items/{item_id}/test/submit")
def test_submit(item_id: int, body: SubmitIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)) -> dict:
    item = _own_item(db, item_id, user)
    attempt = db.get(TestAttempt, body.attempt_id)
    if attempt is None or attempt.item_id != item.id:
        raise HTTPException(404, "attempt not found")
    try:
        with llm_router.log_to(db, item.goal_id):
            result = submit_attempt(db, attempt, body.answers, planner.propose_review)
    except ValueError as e:
        raise HTTPException(409, str(e))
    db.commit()
    result["new_certificates"] = [cert_out(c) for c in result["new_certificates"]]
    view = view_for_goal(db, item.goal_id)
    result["concept_names"] = {c: view.concept_name(c) for c in result["concept_scores"]}
    return result


def _cert(db: Session, public_id: str) -> Certificate | None:
    return db.scalar(select(Certificate).where(Certificate.public_id == public_id))


@router.get("/certificates/{public_id}/pdf")
def certificate_pdf(public_id: str, db: Session = Depends(get_db)) -> Response:
    cert = _cert(db, public_id)
    if cert is None:
        raise HTTPException(404, "certificate not found")
    pdf = render_pdf(cert, db.get(User, cert.user_id).name)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="certificate-{public_id}.pdf"'})


@router.get("/verify/{public_id}")
def verify(public_id: str, db: Session = Depends(get_db)) -> dict:
    cert = _cert(db, public_id)
    if cert is None:
        return {"valid": False}
    return {"valid": True, "holder": db.get(User, cert.user_id).name, **cert_out(cert)}
