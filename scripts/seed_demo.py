"""Seed a demo learner: React goal with js_* + html_basics skipped by the diagnostic.

Then log in as "demo" and fail the "Data Fetching in React" test on the Fetch API questions -> js_fetch branch.
Usage (repo root): .venv/Scripts/python scripts/seed_demo.py   (uses the same DB as `make api`)
"""
import os
import sys
from datetime import date, timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
os.chdir(BACKEND)  # DATABASE_URL is relative to backend/, like `make api`
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.engine.path_builder import create_goal, submit_diagnostic  # noqa: E402
from app.models import Goal, User  # noqa: E402

NAME = "demo"
KNOWN = {"js_basics", "js_functions", "js_async", "js_fetch", "html_basics"}


def main() -> None:
    init_db()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.name == NAME))
        if user is None:
            user = User(name=NAME)
            db.add(user)
            db.flush()
        goal = db.scalar(select(Goal).where(Goal.user_id == user.id, Goal.cluster_id == "react"))
        if goal is None:
            goal = create_goal(db, user.id, "react", date.today() + timedelta(days=21), 6)
            answers = {q["id"]: q["correct_index"] if q["concept_id"] in KNOWN else (q["correct_index"] + 1) % 4
                       for q in goal.diagnostic}
            submit_diagnostic(db, goal, answers)
            db.commit()
            print(f"Seeded user '{NAME}' (id {user.id}), react goal {goal.id}: path = React basics -> hooks -> data fetching.")
        else:
            print(f"User '{NAME}' already has react goal {goal.id}; nothing to do.")
        print("Pass the first two modules, then answer the Fetch API questions wrong in 'Data Fetching in React'.")


if __name__ == "__main__":
    main()
