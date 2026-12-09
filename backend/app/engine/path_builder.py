"""Goal creation, diagnostic grading and main-path construction.

An optional `proposer` (planner.py in live mode) may suggest the path; `validate_plan` decides what is actually used.
"""
import random
from collections.abc import Callable
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine import graph
from app.engine.graph_store import store_template, view_for_goal
from app.models import Goal, Mastery, PathItem

# proposer(cluster_id, profile, confidences, candidates) -> (concept_ids, rationale, source) or None
Proposer = Callable[[str, dict, dict[str, float], list[str]], tuple[list[str], str, str] | None]
Pool = Callable[[str], list[dict]]


def bank_pool(concept_id: str) -> list[dict]:
    """Default question source: the hand-written bank."""
    return graph.question_bank()[concept_id]


def create_goal(db: Session, user_id: int, cluster_id: str, deadline: date, weekly_hours: float,
                rng: random.Random | None = None, profile: dict | None = None, pool: Pool = bank_pool) -> Goal:
    """Create a goal, store its graph (the MERN role template for `cluster_id`) and 1 random diagnostic question per
    target concept (stored server-side)."""
    if cluster_id not in graph.clusters():
        raise ValueError(f"unknown cluster {cluster_id}")
    rng = rng or random.Random()
    goal = Goal(user_id=user_id, cluster_id=cluster_id, deadline=deadline, weekly_hours=weekly_hours,
                status="active", diagnostic=[], profile=profile or {})
    db.add(goal)
    db.flush()
    store_template(db, goal)
    goal.diagnostic = [rng.choice(pool(cid)) for cid in view_for_goal(db, goal).target_concepts()]
    db.flush()
    return goal


def submit_diagnostic(db: Session, goal: Goal, answers: dict[str, int], proposer: Proposer | None = None) -> dict[str, float]:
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
    build_path(db, goal, proposer, confidences)
    return confidences


def validate_plan(proposed: list[str], cluster_id: str, mastered: set[str], view=None) -> list[str]:
    """Turn a proposed concept list into a safe path: known, non-mastered target concepts only (no duplicates),
    the cluster's own non-mastered concepts always included, prerequisites always before what needs them.
    Skipping a non-mastered prerequisite is allowed (it stays unmastered, so a later fail can branch to it).
    `view`: the goal's GraphView (default: the static catalog, where `cluster_id` selects the cluster)."""
    g = view or graph
    targets = set(g.target_concepts(cluster_id))
    keep = [c for c in dict.fromkeys(p for p in proposed if isinstance(p, str)) if c in targets and c not in mastered]
    keep += [c for c in g.cluster_concepts(cluster_id) if c not in mastered and c not in keep]
    return g.preferred_order(keep)


def build_path(db: Session, goal: Goal, proposer: Proposer | None = None,
               confidences: dict[str, float] | None = None) -> list[PathItem]:
    """One main item per planned concept; first available, rest locked.
    Standard plan: every non-mastered target concept in topological order. A proposer's plan is used after validation."""
    view = view_for_goal(db, goal)
    mastered = set(db.scalars(select(Mastery.concept_id).where(Mastery.goal_id == goal.id, Mastery.mastered)))
    todo = [cid for cid in view.target_concepts() if cid not in mastered]
    proposal = proposer(goal.cluster_id, goal.profile or {}, confidences or {}, todo) if proposer and todo else None
    # A proposal without a single usable concept is treated as broken (not as "skip every prerequisite").
    if proposal and any(c in todo for c in proposal[0]):
        ids, rationale, source = proposal
        todo, goal.plan_source, goal.plan_rationale = validate_plan(ids, goal.cluster_id, mastered, view), source, rationale[:1000]
    items = [PathItem(goal_id=goal.id, concept_id=cid, title=view.concept_name(cid), position=i, kind="main",
                      status="available" if i == 0 else "locked", depth=0)
             for i, cid in enumerate(todo)]
    db.add_all(items)
    if not items:
        goal.status = "completed"
    db.flush()
    return items
