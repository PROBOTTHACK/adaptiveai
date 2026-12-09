"""Deterministic state machine: pass -> advance/merge/complete; fail with gaps -> branch; else retry.

No LLM calls in here. An optional `reviewer` may suggest which prerequisites a branch reviews; the suggestion is
validated (`review_concepts`) and never decides pass/fail.
"""
import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.engine.graph_store import view_for_goal
from app.engine.grader import GradeResult, grade
from app.models import Branch, Certificate, Goal, Mastery, PathItem, TestAttempt

# reviewer(item_concept_id, candidates, context{scores, wrong, profile}) -> chosen concept ids or None
Reviewer = Callable[[str, list[str], dict], list[str] | None]


def _mastery(db: Session, goal_id: int, concept_id: str) -> Mastery:
    m = db.scalar(select(Mastery).where(Mastery.goal_id == goal_id, Mastery.concept_id == concept_id))
    if m is None:
        m = Mastery(goal_id=goal_id, concept_id=concept_id, confidence=0.0, mastered=False)
        db.add(m)
    return m


def has_passed_item(db: Session, goal_id: int, concept_id: str) -> bool:
    """True if any PathItem (main or branch) for this concept is passed in this goal."""
    return db.scalar(select(PathItem.id).where(PathItem.goal_id == goal_id, PathItem.concept_id == concept_id,
                                               PathItem.status == "passed").limit(1)) is not None


def find_gaps(db: Session, item: PathItem, concept_scores: dict[str, float]) -> list[str]:
    """Prereqs of the item scoring < 0.5 that have no passed PathItem in this goal (prereq order)."""
    return [p for p in view_for_goal(db, item.goal_id).prereqs(item.concept_id)
            if p in concept_scores and concept_scores[p] < config.MIN_CONCEPT_SCORE
            and not has_passed_item(db, item.goal_id, p)]


def review_concepts(db: Session, item: PathItem, concept_scores: dict[str, float], wrong: list[str],
                    reviewer: Reviewer | None = None) -> list[str]:
    """Concepts for a remediation branch after a fail. Default: `find_gaps`.
    A reviewer (planner.py in live mode) may pick others, but only among the item's transitive prerequisites without a
    passed item in this goal; its first MAX_BRANCH_ITEMS valid picks, run in prerequisite order. Nothing valid -> `find_gaps`."""
    gaps = find_gaps(db, item, concept_scores)
    if reviewer is None:
        return gaps
    view = view_for_goal(db, item.goal_id)
    candidates = [c for c in view.topo_order(view.ancestors(item.concept_id))
                  if not has_passed_item(db, item.goal_id, c)]
    if not candidates:
        return gaps
    goal = db.get(Goal, item.goal_id)
    picked = reviewer(item.concept_id, candidates, {"scores": concept_scores, "wrong": wrong, "profile": goal.profile or {}})
    chosen = [c for c in dict.fromkeys(picked or ()) if c in candidates][: config.MAX_BRANCH_ITEMS]
    return [c for c in candidates if c in chosen] or gaps


def create_branch(db: Session, item: PathItem, gaps: list[str]) -> Branch:
    """Pause `item` and spawn a remediation branch of up to 3 mini-modules (first available)."""
    branch = Branch(goal_id=item.goal_id, parent_item_id=item.id, depth=item.depth + 1, status="active")
    db.add(branch)
    db.flush()
    view = view_for_goal(db, item.goal_id)
    for i, cid in enumerate(gaps[: config.MAX_BRANCH_ITEMS]):
        db.add(PathItem(goal_id=item.goal_id, concept_id=cid, title=f"Review: {view.concept_name(cid)}",
                        position=i, kind="branch", status="available" if i == 0 else "locked",
                        branch_id=branch.id, depth=branch.depth))
        _mastery(db, item.goal_id, cid).mastered = False
    item.status = "paused"
    db.flush()
    return branch


def _next_locked(db: Session, item: PathItem) -> PathItem | None:
    """Next item after `item` in the same lane (main path or same branch)."""
    q = select(PathItem).where(PathItem.goal_id == item.goal_id, PathItem.position > item.position,
                               PathItem.status == "locked")
    q = q.where(PathItem.branch_id == item.branch_id) if item.kind == "branch" else q.where(PathItem.kind == "main")
    return db.scalar(q.order_by(PathItem.position).limit(1))


def issue_certificates(db: Session, goal: Goal) -> list[Certificate]:
    """Certify the goal's own cluster once all its concepts are mastered (once per user).

    Prerequisite clusters are never certified by a goal: their mastery may come only from diagnostic answers.
    """
    mastered = set(db.scalars(select(Mastery.concept_id).where(Mastery.goal_id == goal.id, Mastery.mastered)))
    have = set(db.scalars(select(Certificate.cluster_id).where(Certificate.user_id == goal.user_id)))
    new = []
    core = view_for_goal(db, goal).core_concepts()  # the cluster's concepts = the goal's must_have nodes
    for cl in sorted({goal.cluster_id} - have):
        if all(c in mastered for c in core):
            cert = Certificate(user_id=goal.user_id, goal_id=goal.id, cluster_id=cl, public_id=uuid.uuid4().hex[:16])
            db.add(cert)
            new.append(cert)
    db.flush()
    return new


def apply_result(db: Session, item: PathItem, result: GradeResult, reviewer: Reviewer | None = None,
                 wrong: list[str] | None = None) -> dict:
    """Apply a graded test to the path. Returns {outcome, branch_id, new_certificates}."""
    goal = db.get(Goal, item.goal_id)
    if not result.passed:
        gaps = review_concepts(db, item, result.concept_scores, wrong or [], reviewer)
        if gaps and item.depth < config.MAX_DEPTH:
            branch = create_branch(db, item, gaps)
            return {"outcome": "branch_created", "branch_id": branch.id, "new_certificates": []}
        item.status = "in_progress"
        db.flush()
        return {"outcome": "retry", "branch_id": None, "new_certificates": []}

    item.status = "passed"
    for cid, score in result.concept_scores.items():
        # Passing a module masters its own concept even at 2/3 (otherwise its certificate could never be earned).
        if score >= config.MASTERY_SCORE or cid == item.concept_id:
            m = _mastery(db, goal.id, cid)
            m.mastered, m.confidence = True, max(m.confidence, score)
    nxt = _next_locked(db, item)
    if nxt:
        nxt.status = "available"
        outcome = "advance"
    elif item.kind == "branch":
        branch = db.get(Branch, item.branch_id)
        branch.status = "resolved"
        db.get(PathItem, branch.parent_item_id).status = "in_progress"
        outcome = "merged"
    else:
        goal.status = "completed"
        outcome = "goal_completed"
    db.flush()
    certs = issue_certificates(db, goal)
    return {"outcome": outcome, "branch_id": item.branch_id, "new_certificates": certs}


def submit_attempt(db: Session, attempt: TestAttempt, responses: dict[str, int],
                   reviewer: Reviewer | None = None) -> dict:
    """Grade an open attempt, store the result, and drive the state machine."""
    if attempt.responses is not None:
        raise ValueError("attempt already submitted")
    item = db.get(PathItem, attempt.item_id)
    if item.status != "in_progress":  # stale attempt: item was paused/passed by another attempt
        raise ValueError(f"item {item.id} is {item.status}; attempt {attempt.id} is stale")
    newest = db.scalar(select(TestAttempt.id).where(TestAttempt.item_id == item.id)
                       .order_by(TestAttempt.id.desc()).limit(1))
    if newest != attempt.id:  # e.g. started before a branch, submitted after the merge
        raise ValueError(f"attempt {attempt.id} is stale; only the newest attempt can be submitted")
    result = grade(attempt.questions, responses)
    attempt.responses = responses
    attempt.overall, attempt.concept_scores, attempt.passed = result.overall, result.concept_scores, result.passed
    wrong = [q["question"] for q in attempt.questions if responses.get(q["id"]) != q["correct_index"]]
    outcome = apply_result(db, item, result, reviewer, wrong)
    return {"overall": result.overall, "concept_scores": result.concept_scores, "passed": result.passed,
            "per_question": result.per_question, **outcome}
