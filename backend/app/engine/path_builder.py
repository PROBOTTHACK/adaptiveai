"""Goal creation, diagnostic grading and main-path construction."""
import random
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine import graph
from app.models import Goal, Mastery, PathItem


def create_goal(db: Session, user_id: int, cluster_id: str, deadline: date, weekly_hours: float,
                rng: random.Random | None = None) -> Goal:
    """Create a goal with 1 random diagnostic question per target concept (stored server-side)."""
    if cluster_id not in graph.clusters():
        raise ValueError(f"unknown cluster {cluster_id}")
    rng = rng or random.Random()
    diagnostic = [rng.choice(graph.question_bank()[cid]) for cid in graph.target_concepts(cluster_id)]
    goal = Goal(user_id=user_id, cluster_id=cluster_id, deadline=deadline, weekly_hours=weekly_hours,
                status="active", diagnostic=diagnostic)
    db.add(goal)
    db.flush()
    return goal


def submit_diagnostic(db: Session, goal: Goal, answers: dict[str, int]) -> dict[str, float]:
    """Correct -> confidence 1.0 + mastered (skipped from path); wrong -> 0.0. Then builds the path."""
    if goal.diagnostic_done:
        raise ValueError("diagnostic already submitted")
    confidences = {}
    for q in goal.diagnostic:
        ok = answers.get(q["id"]) == q["correct_index"]
        confidences[q["concept_id"]] = 1.0 if ok else 0.0
        db.add(Mastery(goal_id=goal.id, concept_id=q["concept_id"], confidence=confidences[q["concept_id"]],
                       mastered=ok))
    goal.diagnostic_done = True
    db.flush()
    build_path(db, goal)
    return confidences


def build_path(db: Session, goal: Goal) -> list[PathItem]:
    """One main item per non-mastered target concept, topological order; first available, rest locked."""
    mastered = set(db.scalars(select(Mastery.concept_id).where(Mastery.goal_id == goal.id, Mastery.mastered)))
    todo = [cid for cid in graph.target_concepts(goal.cluster_id) if cid not in mastered]
    items = [PathItem(goal_id=goal.id, concept_id=cid, title=graph.concept_name(cid), position=i, kind="main",
                      status="available" if i == 0 else "locked", depth=0)
             for i, cid in enumerate(todo)]
    db.add_all(items)
    if not items:
        goal.status = "completed"
    db.flush()
    return items
