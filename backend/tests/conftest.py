import os
import random
from datetime import date, timedelta

os.environ["LLM_MODE"] = "mock"  # tests always run mock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import init_db
from app.engine.branching import submit_attempt
from app.engine.path_builder import create_goal, submit_diagnostic
from app.engine.test_builder import start_attempt
from app.models import PathItem, User


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    init_db(engine)
    with Session(engine) as s:
        yield s


def make_goal(db, cluster="react", known=(), seed=0):
    """Goal whose diagnostic is answered correctly exactly for concepts in `known`."""
    user = db.scalar(select(User).where(User.name == "t")) or User(name="t")
    db.add(user)
    db.flush()
    goal = create_goal(db, user.id, cluster, date.today() + timedelta(days=28), 5, random.Random(seed))
    answers = {q["id"]: q["correct_index"] if q["concept_id"] in known else (q["correct_index"] + 1) % 4
               for q in goal.diagnostic}
    submit_diagnostic(db, goal, answers)
    return goal


def answers_for(attempt, wrong=()):
    """Correct answers except for questions whose concept is in `wrong`."""
    return {q["id"]: (q["correct_index"] + 1) % 4 if q["concept_id"] in wrong else q["correct_index"]
            for q in attempt.questions}


def take(db, item, wrong=(), seed=0):
    """Start and submit a test for `item`, getting `wrong` concepts' questions wrong."""
    attempt = start_attempt(db, item, random.Random(seed))
    return submit_attempt(db, attempt, answers_for(attempt, wrong))


def main_item(db, goal, concept_id):
    return db.scalar(select(PathItem).where(PathItem.goal_id == goal.id, PathItem.kind == "main",
                                            PathItem.concept_id == concept_id))


def branch_items(db, branch_id):
    return list(db.scalars(select(PathItem).where(PathItem.branch_id == branch_id).order_by(PathItem.position)))


JS_AND_HTML = ("js_basics", "js_functions", "js_async", "js_fetch", "html_basics")
