"""Orchestrator (FULL_SPEC 2.1): deterministic Python that runs background jobs. Not an LLM.

`run_job(bind, job_id)` is what FastAPI BackgroundTasks calls: it opens its own session on the request's engine, runs the
job type's handler, and records progress, success or a learner-safe failure. Handlers call agents; agents propose,
the engine validates. Job types: `build_curriculum` (M4), `build_questions` (M6: a roadmap topic's question pool, live mode). A handler may
return follow-up job ids, which run right after it in the same background task.
"""
import logging
from datetime import date, datetime, timezone
from datetime import time as dtime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config, jobs, node_flow, questions, role_packs
from app.agents import assessment
from app.agents import curriculum as curriculum_agent
from app.engine.graph_store import store_plan
from app.llm import router as llm_router
from app.llm import trace
from app.models import AgentRun, Goal, Job, Node

log = logging.getLogger(__name__)
CURRICULUM_STAGES = ("reading", "researching", "designing", "checking", "scheduling")
GENERIC_FAILURE = "Something went wrong while building your roadmap. Try again."
QUESTIONS_FAILED = "We couldn't prepare questions for this topic right now. Try again in a minute."
LESSONS_FAILED = "We couldn't prepare this lesson right now. Try again in a minute."
FAILURES = {"build_questions": QUESTIONS_FAILED, "build_syllabus": LESSONS_FAILED, "build_lesson": LESSONS_FAILED,
            "build_branch_item": LESSONS_FAILED}


def build_curriculum(db: Session, job: Job) -> list[int]:
    """Curriculum Architect for a roadmap goal, then validate (inside the agent), store and mark the goal ready."""
    goal = db.get(Goal, job.goal_id)
    if goal is None:
        raise ValueError("This goal no longer exists.")

    def progress(stage: str, message: str) -> None:
        jobs.set_progress(db, job, stage, CURRICULUM_STAGES.index(stage) + 1, len(CURRICULUM_STAGES), message)

    deadline = job.payload.get("deadline")
    with llm_router.log_to(db, goal.id):
        res = curriculum_agent.run(goal.goal_text, goal.weekly_hours, date.fromisoformat(deadline) if deadline else None,
                                   goal.profile, progress=progress, db=db)
    progress("scheduling", "Scheduling your weeks")
    parsed = {**res.data["parsed"], "fits": res.data["report"]["fits"]}
    new_pack = parsed.pop("learned_new", False) and parsed.get("learned")
    goal.cluster_id = (parsed.get("template") or (role_packs.cluster_id(parsed["learned"]) if parsed.get("learned")
                                                  else "custom"))[:40]
    goal.parsed, goal.horizon_weeks = parsed, parsed["horizon_weeks"]
    goal.deadline = date.fromisoformat(parsed["deadline"])
    goal.plan_source, goal.plan_rationale = res.source[:40], res.rationale[:1000]
    cur = store_plan(db, goal.id, res.data["plan"], res.source)
    cur.sources, cur.evidence_kind = res.data["sources"], res.data["evidence_kind"]
    goal.curriculum_status = "ready"
    db.flush()
    _, _, unlocked = node_flow.ensure_states(db, goal)
    follow_ups = node_flow.queue_question_jobs(db, goal, unlocked)
    if new_pack and config.LLM_MODE == "live":  # M10b: fill the new pack's questions after this learner's first topics
        follow_ups.append(queue_prewarm(db, new_pack, questions.level_of(goal.profile)).id)
    db.commit()
    return follow_ups


PREWARM_PAUSED = "Daily pre-warm limit reached: the rest fills on demand or with scripts/role_packs.py --prewarm."


def queue_prewarm(db: Session, pack: str, level: str) -> Job:
    t = role_packs.template_of(pack) or {"version": 1}
    return jobs.enqueue_next(db, "prewarm_pack", f"prewarm_pack:{pack}:v{t['version']}:{level}", None,
                             {"pack": pack, "level": level})


def prewarm_used_today(db: Session) -> int:
    """Non-mock LLM calls today that belong to no goal (pack pre-warming)."""
    since = datetime.combine(datetime.now(timezone.utc).date(), dtime.min, tzinfo=timezone.utc)
    return db.scalar(select(func.count()).select_from(AgentRun).where(
        AgentRun.goal_id.is_(None), AgentRun.provider != "mock", AgentRun.created_at >= since))


def prewarm_pack(db: Session, job: Job) -> list[int]:
    """M10b: generate + verify a question pool for every topic of a new role pack, in roadmap order, with no goal (so
    no learner's daily budget is used) and at most `PACK_PREWARM_DAILY` calls a day. Verified pools join the pack's
    bank (`assessment.warm_pool`). A topic that fails is skipped; the learner's own build retries it on demand."""
    pack, level = job.payload["pack"], job.payload["level"]
    t = role_packs.template_of(pack)
    if t is None:
        raise ValueError(f"No role pack named {pack}.")
    topics = [n for n in t["nodes"] if n.get("kind") != "project"
              and not role_packs.ready_questions(pack, n["key"])]
    warmed = 0
    for i, n in enumerate(topics, 1):
        if prewarm_used_today(db) >= config.PACK_PREWARM_DAILY:
            jobs.set_progress(db, job, "paused", i - 1, len(topics), PREWARM_PAUSED)
            return []
        jobs.set_progress(db, job, "writing", i - 1, len(topics), f"Questions for {n.get('title', n['key'])}")
        node = {**n, "subtopics": [{"key": k, "title": s if isinstance(s, str) else s.get("title", k)}
                                   for k, s in zip(role_packs.subtopic_keys(n), n.get("subtopics", []))]}
        with llm_router.log_to(db, None):
            warmed += assessment.warm_pool(db, role_packs.cluster_id(pack), node, level) not in ("failed", "cached")
    jobs.set_progress(db, job, "ready", len(topics), len(topics), f"{warmed} topics got new questions")
    return []


def build_questions(db: Session, job: Job) -> list[int]:
    """Assessment Agent: generate + verify one topic's question pool (FULL_SPEC 2.5)."""
    node = db.get(Node, job.payload["node_id"])
    if node is None:
        raise ValueError("This topic no longer exists.")
    topic = next(t for t in node_flow.topics(db, node_flow.db_curriculum(db, node)) if t["id"] == node.id)
    jobs.set_progress(db, job, "writing", 1, 2, "Writing and checking questions")
    with llm_router.log_to(db, job.goal_id):
        result = assessment.warm_pool(db, job.payload["scope"], topic, job.payload["level"])
    if result == "failed":
        raise ValueError(QUESTIONS_FAILED)
    jobs.set_progress(db, job, "ready", 2, 2, "Questions ready")
    return []


def build_syllabus(db: Session, job: Job) -> list[int]:
    """DeepDive Agent for one topic, then prefetch its first lesson (FULL_SPEC 2.3, section 9)."""
    from app import lesson_flow
    node = db.get(Node, job.payload["node_id"])
    if node is None:
        raise ValueError("This topic no longer exists.")
    jobs.set_progress(db, job, "planning", 1, 1, "Planning your lessons")
    with llm_router.log_to(db, job.goal_id):
        return lesson_flow.build_syllabus_job(db, node, job.payload["level"])


def build_lesson(db: Session, job: Job) -> list[int]:
    """Content Agent for one lesson: gather sources, compose, store (FULL_SPEC 2.4)."""
    from app import lesson_flow
    node = db.get(Node, job.payload["node_id"])
    if node is None:
        raise ValueError("This topic no longer exists.")
    jobs.set_progress(db, job, "writing", 1, 1, "Reading sources and writing the lesson")
    with llm_router.log_to(db, job.goal_id):
        lesson_flow.build_lesson_job(db, node, job.payload["lesson_key"], job.payload["level"], job.payload["scope"])
    return []


def build_branch_item(db: Session, job: Job) -> list[int]:
    """A remedial item's lesson (+ questions for a new micro-concept) (FULL_SPEC 6.4, M8a)."""
    from app import branch_flow
    jobs.set_progress(db, job, "writing", 1, 1, "Preparing your refresher")
    with llm_router.log_to(db, job.goal_id):
        branch_flow.build_item_job(db, job.payload["item_id"], job.payload["level"])
    return []


HANDLERS = {"build_curriculum": build_curriculum, "build_questions": build_questions,
            "build_syllabus": build_syllabus, "build_lesson": build_lesson, "build_branch_item": build_branch_item,
            "prewarm_pack": prewarm_pack}


def _failed(db: Session, job_id: int, message: str) -> None:
    """Drop a half-stored curriculum but keep every agent_runs row (they say why the job failed)."""
    runs = [{c.key: getattr(r, c.key) for c in AgentRun.__table__.columns if c.key != "id"}
            for r in db.new if isinstance(r, AgentRun)]
    db.rollback()
    db.add_all(AgentRun(**r) for r in runs)
    job = db.get(Job, job_id)
    jobs.fail(db, job, message)
    if job.type == "build_curriculum" and job.goal_id is not None:
        goal = db.get(Goal, job.goal_id)
        if goal is not None and goal.curriculum_status == "building":
            goal.curriculum_status = "failed"
            db.commit()


def run_job(bind, job_id: int) -> None:
    """Run one queued job to the end. A job that is not queued (already running, done or failed) is left alone."""
    with Session(bind) as db:
        job = db.get(Job, job_id)
        if job is None or job.status != "queued":
            return
        jobs.start(db, job)
        follow_ups: list[int] = []
        with trace.context(job_id=job_id, job=job.type, goal_id=job.goal_id):
            trace.write("job", status="running")
            try:
                follow_ups = HANDLERS[job.type](db, job) or []
                jobs.finish(db, job)
                trace.write("job", status="done", follow_ups=follow_ups)
            except ValueError as e:  # a reason the learner can act on (e.g. no roadmap possible for this role)
                _failed(db, job_id, str(e))
                trace.write("job", status="failed", error=str(e))
            except Exception as e:  # anything else: log it, never show it
                log.exception("job %s (%s) crashed", job_id, job.type)
                _failed(db, job_id, FAILURES.get(job.type, GENERIC_FAILURE))
                trace.write("job", status="crashed", error=f"{type(e).__name__}: {str(e)[:300]}")
    for follow_up in follow_ups:
        run_job(bind, follow_up)
