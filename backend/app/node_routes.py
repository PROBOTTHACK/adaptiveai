"""Roadmap topic endpoints (FULL_SPEC section 10, M6). Owner check: node -> curriculum -> goal -> X-User-Id.
Only topics of a goal's active curriculum are reachable. Answers and explanations come back only after a submit.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app import lesson_flow, monitor_routes, node_flow
from app.agents import orchestrator
from app.db import get_db
from app.engine.graph_store import active_curriculum
from app.models import Curriculum, Goal, Node, User
from app.routers import cert_out, current_user
from app.schemas import LessonDoneIn, SubmitIn

router = APIRouter()
KINDS = ("diagnostic", "gate")


def _own_node(db: Session, node_id: int, user: User) -> Node:
    node = db.get(Node, node_id)
    cur = db.get(Curriculum, node.curriculum_id) if node else None
    goal = db.get(Goal, cur.goal_id) if cur else None
    if goal is None or goal.user_id != user.id or goal.kind != "roadmap" or not cur.active \
            or goal.curriculum_status != "ready" or active_curriculum(db, goal.id).id != cur.id:
        raise HTTPException(404, "topic not found")
    return node


def out_goal(db: Session, node: Node) -> int:
    return db.get(Curriculum, node.curriculum_id).goal_id


def _run_later(background: BackgroundTasks, db: Session, job_ids: list[int]) -> None:
    for job_id in job_ids or []:
        background.add_task(orchestrator.run_job, db.get_bind(), job_id)


@router.get("/nodes/{node_id}")
def get_node(node_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return node_flow.node_out(db, _own_node(db, node_id, user))


@router.post("/nodes/{node_id}/{kind}/start")
def start_test(node_id: int, kind: str, background: BackgroundTasks, user: User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    if kind not in KINDS:
        raise HTTPException(404, "unknown test")
    node = _own_node(db, node_id, user)
    try:
        out = node_flow.start(db, node, kind)
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    if out.get("job_id"):
        _run_later(background, db, [out["job_id"]])
    return out


@router.post("/nodes/{node_id}/{kind}/submit")
def submit_test(node_id: int, kind: str, body: SubmitIn, background: BackgroundTasks,
                user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if kind not in KINDS:
        raise HTTPException(404, "unknown test")
    node = _own_node(db, node_id, user)
    try:
        out = node_flow.submit(db, node, kind, body.attempt_id, body.answers)
        out["new_certificates"] = [cert_out(c) for c in out["new_certificates"]]
    except LookupError:
        raise HTTPException(404, "attempt not found")
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    _run_later(background, db, out["job_ids"])
    monitor_routes.record(db, out_goal(db, node))
    return out


@router.post("/nodes/{node_id}/learn")
def learn(node_id: int, background: BackgroundTasks, user: User = Depends(current_user),
          db: Session = Depends(get_db)) -> dict:
    node = _own_node(db, node_id, user)
    try:
        job_ids = node_flow.learn(db, node)
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    _run_later(background, db, job_ids)
    return node_flow.node_out(db, node)


@router.post("/nodes/{node_id}/complete")
def complete(node_id: int, background: BackgroundTasks, user: User = Depends(current_user),
             db: Session = Depends(get_db)) -> dict:
    node = _own_node(db, node_id, user)
    try:
        out = node_flow.complete_project(db, node)
        out["new_certificates"] = [cert_out(c) for c in out["new_certificates"]]
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    _run_later(background, db, out["job_ids"])
    return {**out, "node": node_flow.node_out(db, node)}


@router.get("/nodes/{node_id}/syllabus")
def syllabus(node_id: int, background: BackgroundTasks, user: User = Depends(current_user),
             db: Session = Depends(get_db)) -> dict:
    node = _own_node(db, node_id, user)
    try:
        out, job_ids = lesson_flow.syllabus_out(db, node)
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    _run_later(background, db, job_ids)
    return out


@router.get("/nodes/{node_id}/lessons/{lesson_key}")
def lesson(node_id: int, lesson_key: str, background: BackgroundTasks, user: User = Depends(current_user),
           db: Session = Depends(get_db)) -> dict:
    node = _own_node(db, node_id, user)
    try:
        out, job_ids = lesson_flow.lesson_out(db, node, lesson_key)
    except LookupError:
        raise HTTPException(404, "lesson not found")
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    _run_later(background, db, job_ids)
    return out


@router.post("/nodes/{node_id}/lessons/{lesson_key}/complete")
def complete_lesson(node_id: int, lesson_key: str, body: LessonDoneIn, user: User = Depends(current_user),
                    db: Session = Depends(get_db)) -> dict:
    node = _own_node(db, node_id, user)
    try:
        out = lesson_flow.complete(db, node, lesson_key, body.minutes_spent)
    except LookupError:
        raise HTTPException(404, "lesson not found")
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    monitor_routes.record(db, out_goal(db, node))
    return out
