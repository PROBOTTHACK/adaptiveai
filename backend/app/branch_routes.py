"""Remedial item endpoints (FULL_SPEC section 10, M8a). Owner check: item -> goal -> X-User-Id.
Answers and explanations come back only after a submit."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app import branch_flow, monitor_routes, node_flow
from app.db import get_db
from app.models import Goal, RemedialItem, User
from app.node_routes import _run_later
from app.routers import current_user
from app.schemas import SubmitIn

router = APIRouter()


def _own_item(db: Session, item_id: int, user: User) -> tuple[Goal, RemedialItem]:
    item = db.get(RemedialItem, item_id)
    goal = db.get(Goal, item.goal_id) if item else None
    if goal is None or goal.user_id != user.id or goal.kind != "roadmap":
        raise HTTPException(404, "refresher not found")
    return goal, item


@router.get("/remedial/{item_id}")
def get_item(item_id: int, background: BackgroundTasks, user: User = Depends(current_user),
             db: Session = Depends(get_db)) -> dict:
    goal, item = _own_item(db, item_id, user)
    out, job_ids = branch_flow.item_out(db, goal, item)
    db.commit()
    _run_later(background, db, job_ids)
    return out


@router.post("/remedial/{item_id}/lesson/complete")
def lesson_complete(item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    goal, item = _own_item(db, item_id, user)
    try:
        branch_flow.lesson_done(db, item)
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    return {**branch_flow.item_brief(item), "lesson_done": True, "can_test": True}


@router.post("/remedial/{item_id}/test/start")
def test_start(item_id: int, background: BackgroundTasks, user: User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    goal, item = _own_item(db, item_id, user)
    try:
        out = branch_flow.start_test(db, goal, item)
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    if out.get("job_id"):
        _run_later(background, db, [out["job_id"]])
    return out


@router.post("/remedial/{item_id}/test/submit")
def test_submit(item_id: int, body: SubmitIn, background: BackgroundTasks, user: User = Depends(current_user),
                db: Session = Depends(get_db)) -> dict:
    goal, item = _own_item(db, item_id, user)
    try:
        out = branch_flow.submit_test(db, goal, item, body.attempt_id, body.answers)
    except LookupError:
        raise HTTPException(404, "attempt not found")
    except node_flow.FlowError as e:
        raise HTTPException(409, str(e))
    _run_later(background, db, out["job_ids"])
    monitor_routes.record(db, goal.id)
    return out
