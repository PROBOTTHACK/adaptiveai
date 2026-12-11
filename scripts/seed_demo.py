"""Seed a demo learner: React goal with js_* + html_basics skipped by the diagnostic.

Then sign in as demo@example.com / demo-password (development only) and fail the "Data Fetching in React" test on the Fetch API questions -> js_fetch branch.
Usage (repo root): .venv/Scripts/python scripts/seed_demo.py   (uses the same DB as `make api`)

--behind (M8b, demo F): also a MERN roadmap for "demo" that started 10 weeks ago, 4 weeks before its deadline, with
7 days of "behind" snapshots. Open it: the Monitor shows "Behind" and a "Re-plan available" card.
"""
import argparse
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
os.chdir(BACKEND)  # DATABASE_URL is relative to backend/, like `make api`
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal, migrate  # noqa: E402
from app.engine.path_builder import create_goal, submit_diagnostic  # noqa: E402
from app import auth, config, jobs  # noqa: E402
from app.agents import orchestrator  # noqa: E402
from app.models import Curriculum, Goal, LearnerSignal, User  # noqa: E402
from app.node_flow import ensure_states  # noqa: E402

BEHIND_TEXT = "MERN full stack developer in 4 months"


def seed_behind(db, user: User) -> None:
    """A roadmap goal that is 10 weeks in, 4 weeks before its deadline, and has been behind for a week."""
    goal = db.scalar(select(Goal).where(Goal.user_id == user.id, Goal.kind == "roadmap", Goal.goal_text == BEHIND_TEXT))
    if goal is not None:
        print(f"User '{NAME}' already has the behind roadmap (goal {goal.id}); nothing to do.")
        return
    goal = Goal(user_id=user.id, cluster_id="fullstack_mern", deadline=date.today() + timedelta(weeks=17),
                weekly_hours=12, profile={"level": "beginner"}, kind="roadmap", goal_text=BEHIND_TEXT,
                parsed={"role": "MERN full stack developer"}, horizon_weeks=17, diagnostic=[],
                curriculum_status="building")
    db.add(goal)
    db.flush()
    job = jobs.enqueue(db, "build_curriculum", f"build_curriculum:{goal.id}:1", goal.id, {"deadline": None})
    db.commit()
    orchestrator.run_job(db.get_bind(), job.id)  # mock mode: the role template, synchronously
    db.expire_all()
    goal = db.get(Goal, goal.id)
    if goal.curriculum_status != "ready":
        raise SystemExit("The roadmap did not build (is LLM_MODE=mock?).")
    tops, states, _ = ensure_states(db, goal)
    states["html_basics"].status = "skipped"
    start = datetime.now(timezone.utc) - timedelta(weeks=10)
    for cur in db.scalars(select(Curriculum).where(Curriculum.goal_id == goal.id)):
        cur.created_at = start
    goal.deadline = date.today() + timedelta(weeks=4)
    for i in range(7, 0, -1):
        db.add(LearnerSignal(goal_id=goal.id, kind="pace", day=date.today() - timedelta(days=i),
                             value={"status": "behind", "ratio": 0.1}))
    ensure_states(db, goal)
    db.commit()
    print(f"Seeded roadmap goal {goal.id} for '{NAME}': 10 weeks in, behind for a week. Open it to see the re-plan.")

NAME = "demo"  # the name-only account of older seeds
DEMO_EMAIL, DEMO_PASSWORD = "demo@example.com", "demo-password"  # development only
KNOWN = {"js_basics", "js_functions", "js_async", "js_fetch", "html_basics"}


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--behind", action="store_true", help="also seed a roadmap that is behind (demo F)")
    behind = args.parse_args().behind
    if config.PRODUCTION:
        sys.exit("seed_demo.py makes an account with a published password: not in APP_ENV=production.")
    migrate()
    with SessionLocal() as db:
        user = db.scalar(select(User).where((User.email == DEMO_EMAIL) | (User.name == NAME)))
        if user is None:
            user = User(name=DEMO_EMAIL)
            db.add(user)
        if not user.email:  # also upgrades a name-only "demo" from before email sign-in
            user.email, user.display_name = DEMO_EMAIL, "Demo"
            user.password_hash = auth.hash_password(DEMO_PASSWORD)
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
        if behind:
            seed_behind(db, user)


if __name__ == "__main__":
    main()
