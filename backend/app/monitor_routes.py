"""Learner Monitor + re-plan endpoints (FULL_SPEC section 10, M8b). Owner check: goal -> X-User-Id; roadmap goals
whose curriculum is ready."""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import why
from app.agents import monitor, replanner
from app.db import get_db
from app.models import Curriculum, Goal, Node, User
from app.routers import current_user
from app.schemas import ReplanIn

router = APIRouter()
log = logging.getLogger(__name__)


def _own_goal(db: Session, goal_id: int, user: User) -> Goal:
    goal = db.get(Goal, goal_id)
    if goal is None or goal.user_id != user.id or goal.kind != "roadmap":
        raise HTTPException(404, "goal not found")
    if goal.curriculum_status != "ready":
        raise HTTPException(409, "The roadmap is not ready yet.")
    return goal


def record(db: Session, goal_id: int) -> None:
    """After a lesson or test: update today's snapshot. Never fails the request that called it."""
    try:
        goal = db.get(Goal, goal_id)
        if goal is not None and goal.kind == "roadmap":
            monitor.measure(db, goal)
            db.commit()
    except Exception:
        db.rollback()
        log.exception("monitor snapshot failed")


@router.get("/goals/{goal_id}/monitor")
def get_monitor(goal_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    goal = _own_goal(db, goal_id, user)
    day = monitor.today()
    numbers = monitor.measure(db, goal, day)
    note = monitor.coach(db, goal, numbers, day)
    offer = replanner.offer(db, goal, numbers, day)
    db.commit()
    return {**numbers, "struggle": numbers["struggle"][:5], "retention": numbers["retention"][:5], "coach": note,
            "replan": offer}


@router.get("/goals/{goal_id}/decisions")
def decisions(goal_id: int, node: int | None = None, limit: int = 20, user: User = Depends(current_user),
              db: Session = Depends(get_db)) -> list[dict]:
    """The "Why?" drawer: why a topic (or the roadmap) is where it is. Track goals have none: []."""
    goal = db.get(Goal, goal_id)
    if goal is None or goal.user_id != user.id:
        raise HTTPException(404, "goal not found")
    target = None
    if node is not None:
        target = db.get(Node, node)
        cur = db.get(Curriculum, target.curriculum_id) if target is not None else None
        if cur is None or cur.goal_id != goal.id:
            raise HTTPException(404, "topic not found")
    return why.for_goal(db, goal, target, max(1, min(limit, 100)))


@router.post("/goals/{goal_id}/replan/accept")
def accept(goal_id: int, body: ReplanIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    goal = _own_goal(db, goal_id, user)
    try:
        return replanner.accept(db, goal, body.decision_id)
    except LookupError:
        raise HTTPException(404, "re-plan not found")
    except ValueError as e:
        raise HTTPException(409, str(e))


@router.post("/goals/{goal_id}/replan/dismiss")
def dismiss(goal_id: int, body: ReplanIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    goal = _own_goal(db, goal_id, user)
    try:
        replanner.dismiss(db, goal, body.decision_id)
    except LookupError:
        raise HTTPException(404, "re-plan not found")
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"dismissed": True}
