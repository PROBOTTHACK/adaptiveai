"""Builds module tests: 3 own-concept questions + 1 per prereq (up to 2), avoiding repeats."""
import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.engine import graph
from app.engine.graph_store import view_for_goal
from app.engine.path_builder import Pool, bank_pool
from app.models import PathItem, TestAttempt


def _pick(concept_id: str, n: int, used: set[str], rng: random.Random, pool: Pool) -> list[dict]:
    """n questions of a concept: unused ones first, then reuse previously used ones if the pool runs out."""
    questions = pool(concept_id)
    fresh = [q for q in questions if q["id"] not in used]
    old = [q for q in questions if q["id"] in used]
    rng.shuffle(fresh)
    rng.shuffle(old)
    return (fresh + old)[:n]


def build_test(concept_id: str, used: set[str] | None = None, rng: random.Random | None = None,
               pool: Pool = bank_pool, view=None) -> list[dict]:
    """Return shuffled full questions (with answers) for one test of `concept_id`.
    `pool(concept_id)` supplies the questions: the hand-written bank, or a cached LLM pool in live mode.
    `view`: the goal's GraphView for prerequisites (default: the static catalog)."""
    used = used or set()
    rng = rng or random.Random()
    pres = (view or graph).prereqs(concept_id)[: config.MAX_PREREQS_IN_TEST]
    if not pres:
        questions = _pick(concept_id, config.TEST_SIZE, used, rng, pool)
    else:
        questions = _pick(concept_id, config.OWN_QUESTIONS, used, rng, pool)
        for p in pres:
            questions += _pick(p, 1, used, rng, pool)
    rng.shuffle(questions)
    return questions


def used_question_ids(db: Session, item_id: int) -> set[str]:
    """All question ids shown in earlier attempts of this item."""
    attempts = db.scalars(select(TestAttempt).where(TestAttempt.item_id == item_id))
    return {q["id"] for a in attempts for q in a.questions}


def start_attempt(db: Session, item: PathItem, rng: random.Random | None = None,
                  pool: Pool = bank_pool) -> TestAttempt:
    """Create a TestAttempt for an available/in-progress item; marks the item in_progress."""
    if item.status not in ("available", "in_progress"):
        raise ValueError(f"item {item.id} is {item.status}; cannot start a test")
    questions = build_test(item.concept_id, used_question_ids(db, item.id), rng, pool, view_for_goal(db, item.goal_id))
    attempt = TestAttempt(item_id=item.id, questions=questions)
    item.status = "in_progress"
    db.add(attempt)
    db.flush()
    return attempt


def strip_answers(questions: list[dict]) -> list[dict]:
    """Client-safe view of questions (no correct_index / explanation)."""
    return [{k: q[k] for k in ("id", "concept_id", "question", "options")} for q in questions]
