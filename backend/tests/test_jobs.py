"""M4: background jobs: enqueue, orchestrator.run_job, progress, failures, restart recovery, API, daily LLM ceiling."""
from datetime import date, datetime, timezone

from sqlalchemy import select

from app import config, jobs, llm, planner
from app.agents import curriculum as curriculum_agent
from app.agents import orchestrator
from app.engine.graph_store import active_curriculum
from app.llm import router
from app.models import AgentRun, Goal, Job, User
from test_roadmap import AI_GOAL, login, provider_replying, roadmap


def roadmap_goal(db, text=AI_GOAL, status="building"):
    user = db.scalar(select(User).where(User.name == "j")) or User(name="j")
    db.add(user)
    db.flush()
    goal = Goal(user_id=user.id, cluster_id="custom", deadline=date(2027, 6, 1), weekly_hours=12, kind="roadmap",
                goal_text=text, diagnostic=[], curriculum_status=status)
    db.add(goal)
    db.flush()
    return goal


def queued(db, text=AI_GOAL):
    goal = roadmap_goal(db, text)
    job = jobs.enqueue(db, "build_curriculum", f"build_curriculum:{goal.id}:1", goal.id, {"deadline": None})
    db.commit()
    return goal, job


# --- job rows and the orchestrator ---

def test_enqueue_is_idempotent_per_key(db):
    goal = roadmap_goal(db)
    a = jobs.enqueue(db, "build_curriculum", "k:1", goal.id)
    assert jobs.enqueue(db, "build_curriculum", "k:1", goal.id).id == a.id
    assert jobs.enqueue(db, "build_curriculum", "k:2", goal.id).id != a.id
    assert (a.status, a.progress["stage"]) == ("queued", "queued")


def test_run_job_reports_every_stage_in_order_and_stores_the_roadmap(db, monkeypatch):
    goal, job = queued(db)
    seen = []
    real = jobs.set_progress
    monkeypatch.setattr(jobs, "set_progress", lambda d, j, *args: (seen.append(args), real(d, j, *args)))
    orchestrator.run_job(db.get_bind(), job.id)
    db.expire_all()
    assert [(s, n, of) for s, n, of, _ in seen] == [("reading", 1, 5), ("researching", 2, 5), ("designing", 3, 5),
                                                    ("checking", 4, 5), ("scheduling", 5, 5)]
    job, goal = db.get(Job, job.id), db.get(Goal, goal.id)
    assert (job.status, job.attempts, job.error, job.progress["done"]) == ("done", 1, None, 5)
    assert job.started_at and job.finished_at
    assert (goal.curriculum_status, goal.cluster_id, goal.horizon_weeks) == ("ready", "ai_engineer", 13)
    assert active_curriculum(db, goal.id).source == "template:ai_engineer"
    orchestrator.run_job(db.get_bind(), job.id)  # not queued any more: left alone
    db.expire_all()
    assert db.get(Job, job.id).attempts == 1


def test_learner_facing_failure_marks_job_and_goal_failed(db):
    goal, job = queued(db, "become a pastry chef")  # mock mode: no template for this role
    orchestrator.run_job(db.get_bind(), job.id)
    db.expire_all()
    job = db.get(Job, job.id)
    assert job.status == "failed" and "Try one of: AI Engineer" in job.error
    assert db.get(Goal, goal.id).curriculum_status == "failed" and active_curriculum(db, goal.id) is None


def test_crash_gives_a_generic_message_and_no_raw_text(db, monkeypatch):
    goal, job = queued(db)

    def crash(*a, **k):
        raise RuntimeError("upstream provider said: secret detail")

    monkeypatch.setattr(curriculum_agent, "run", crash)
    orchestrator.run_job(db.get_bind(), job.id)
    db.expire_all()
    job = db.get(Job, job.id)
    assert (job.status, job.error) == ("failed", orchestrator.GENERIC_FAILURE)
    assert db.get(Goal, goal.id).curriculum_status == "failed"


def test_restart_recovery_fails_interrupted_jobs(db):
    goal, job = queued(db)
    jobs.start(db, job)  # "running" when the server stopped
    other = roadmap_goal(db, status="ready")
    done = jobs.enqueue(db, "build_curriculum", f"build_curriculum:{other.id}:1", other.id)
    jobs.finish(db, done)
    assert jobs.recover_interrupted(db.get_bind()) == 1
    db.expire_all()
    assert (db.get(Job, job.id).status, db.get(Job, job.id).error) == ("failed", jobs.INTERRUPTED)
    assert db.get(Goal, goal.id).curriculum_status == "failed"
    assert db.get(Job, done.id).status == "done" and db.get(Goal, other.id).curriculum_status == "ready"


# --- API ---

def test_job_endpoint_ownership_and_building_state(api):
    client, make = api
    h = login(client)
    with make() as s:  # a build that hasn't run yet
        user_id = int(h["X-Test-User-Id"])
        goal = Goal(user_id=user_id, cluster_id="custom", deadline=date(2027, 6, 1), weekly_hours=10, kind="roadmap",
                    goal_text=AI_GOAL, diagnostic=[], curriculum_status="building")
        s.add(goal)
        s.flush()
        job = jobs.enqueue(s, "build_curriculum", f"build_curriculum:{goal.id}:1", goal.id)
        s.commit()
        goal_id, job_id = goal.id, job.id
    cur = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
    assert (cur["status"], cur["job"]["id"], cur["job"]["status"]) == ("building", job_id, "queued")
    assert "nodes" not in cur
    assert client.get(f"/jobs/{job_id}", headers=h).json()["progress"]["stage"] == "queued"
    assert client.get(f"/jobs/{job_id}", headers=login(client, "eve")).status_code == 404
    assert client.get("/jobs/9999", headers=h).status_code == 404
    again = client.post(f"/goals/{goal_id}/curriculum/rebuild", headers=h).json()
    assert again["job"]["id"] == job_id  # already building: same job, nothing new queued


def test_failed_build_can_be_rebuilt(api, monkeypatch):
    client, _ = api
    h = login(client)
    real = curriculum_agent.run

    def flaky(*a, **k):
        raise ValueError("Couldn't reach any model right now.")

    monkeypatch.setattr(curriculum_agent, "run", flaky)
    goal_id = roadmap(client, h).json()["goal"]["id"]
    cur = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
    assert (cur["status"], cur["job"]["status"], cur["job"]["error"]) == \
        ("failed", "failed", "Couldn't reach any model right now.")
    monkeypatch.setattr(curriculum_agent, "run", real)
    body = client.post(f"/goals/{goal_id}/curriculum/rebuild", headers=h).json()
    assert body["job"]["id"] != cur["job"]["id"]
    cur = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
    assert cur["status"] == "ready" and cur["nodes"]
    assert client.post(f"/goals/{goal_id}/curriculum/rebuild", headers=h).status_code == 409


def test_live_build_with_a_dead_provider_still_finishes_from_the_template(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    provider_replying(monkeypatch, lambda body: (503, ""))
    h = login(client)
    body = roadmap(client, h, text="data analyst in 12 weeks").json()
    cur = client.get(f"/goals/{body['goal']['id']}/curriculum", headers=h).json()
    assert cur["status"] == "ready" and cur["source"] == "template:data_analyst"
    assert client.get(f"/jobs/{body['job']['id']}", headers=h).json()["status"] == "done"
    with make() as s:
        rows = [(r.task, r.ok, r.goal_id) for r in s.scalars(select(AgentRun).order_by(AgentRun.id))]
    gid = body["goal"]["id"]
    assert rows[:2] == [("goal_parse", False, gid), ("skill_synthesis", False, gid)]
    # M6: the first unlocked topics then get their question pools queued (all failing here, never the build)
    assert rows[2:] and all(r == ("node_questions", False, gid) for r in rows[2:])


# --- daily LLM-call ceiling ---

def test_goal_daily_ceiling_falls_back_without_calling_providers(db, monkeypatch):
    monkeypatch.setattr(config, "GOAL_DAILY_LLM_CALLS", 2)
    goal, other = roadmap_goal(db), roadmap_goal(db)
    now = datetime.now(timezone.utc)
    db.add_all([AgentRun(goal_id=goal.id, agent="a", task="t", provider=p, created_at=now, error=e)
                for p, e in [("groq", None), ("mock", None), ("none", "goal_budget")]])
    db.flush()
    calls = []

    def fake(*a, **k):
        calls.append(1)
        return {"review": []}, "groq"

    monkeypatch.setattr(llm, "complete_json", fake)
    msgs = router.messages("s", "u")
    assert router.generate("path_review", msgs, planner.ReviewPick, mode="live", db=db, goal_id=goal.id).source == "groq"
    res = router.generate("path_review", msgs, planner.ReviewPick, mode="live", db=db, goal_id=goal.id)
    assert res.data is None and res.source == "template" and len(calls) == 1  # 2 real calls today -> blocked
    last = db.scalars(select(AgentRun).order_by(AgentRun.id.desc())).first()
    assert (last.error, last.fallback_used) == ("goal_budget", True)
    with router.log_to(db, other.id):  # another goal has its own budget
        assert router.generate("path_review", msgs, planner.ReviewPick, mode="live").source == "groq"
    assert router.generate("path_review", msgs, planner.ReviewPick, mode="live").source == "groq"  # no goal: no cap

