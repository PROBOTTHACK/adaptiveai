"""Intent router endpoints (M9b): propose one action for a typed request, then carry it out once confirmed.
Roadmap goals with a ready curriculum, owner only (same check as the Monitor)."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session

from app.agents import intent
from app.db import get_db
from app.engine import intent as rules
from app.models import User
from app.monitor_routes import _own_goal
from app.routers import current_user

router = APIRouter()


class IntentIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=rules.MAX_TEXT)]


@router.get("/goals/{goal_id}/intent/examples")
def examples(goal_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[str]:
    """Example requests built from this roadmap's topics (shown as chips under the box)."""
    return intent.examples(db, _own_goal(db, goal_id, user))


@router.post("/goals/{goal_id}/intent")
def propose(goal_id: int, body: IntentIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    goal = _own_goal(db, goal_id, user)
    return intent.route(db, goal, body.text)


@router.post("/goals/{goal_id}/intent/{decision_id}/confirm")
def confirm(goal_id: int, decision_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    goal = _own_goal(db, goal_id, user)
    try:
        return intent.confirm(db, goal, decision_id)
    except LookupError:
        raise HTTPException(404, "request not found")
    except ValueError as e:
        raise HTTPException(409, str(e))
