"""Background job rows (FULL_SPEC section 9, M4): enqueue, progress, finish/fail, restart recovery. No LLM here.

Jobs run in FastAPI BackgroundTasks (one API worker, SQLite) via `agents.orchestrator.run_job`. The frontend polls
`GET /jobs/{id}` every 2 s. A job's `key` is "<type>:<target>:<version>", so enqueueing the same work twice returns the
job that already exists. `error` is learner-facing text; provider messages never go there.
"""
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.llm import trace
from app.models import Goal, Job

ACTIVE = ("queued", "running")
INTERRUPTED = "The build was interrupted by a server restart. Try again."


def _now() -> datetime:
    return datetime.now(timezone.utc)


def enqueue(db: Session, type: str, key: str, goal_id: int | None = None, payload: dict | None = None) -> Job:
    """The job with this key (any status), or a new queued one. Flushes; the caller commits."""
    job = db.scalar(select(Job).where(Job.key == key))
    if job is None:
        job = Job(type=type, key=key, goal_id=goal_id, payload=payload or {}, status="queued",
                  progress={"stage": "queued", "done": 0, "of": 0, "message": "Waiting to start"})
        db.add(job)
        db.flush()
    return job


def enqueue_next(db: Session, type: str, base_key: str, goal_id: int | None = None,
                 payload: dict | None = None) -> Job:
    """The newest job for `base_key` when it is queued, running or done; after a failure (or none yet) a new one with
    the next attempt number ("<base_key>:<n>"). Flushes; the caller commits."""
    latest = db.scalar(select(Job).where(Job.key.like(f"{base_key}:%")).order_by(Job.id.desc()).limit(1))
    if latest is not None and latest.status != "failed":
        return latest
    n = db.scalar(select(func.count()).select_from(Job).where(Job.key.like(f"{base_key}:%"))) + 1
    return enqueue(db, type, f"{base_key}:{n}", goal_id, payload)


def latest_for_goal(db: Session, goal_id: int, type: str) -> Job | None:
    return db.scalar(select(Job).where(Job.goal_id == goal_id, Job.type == type).order_by(Job.id.desc()).limit(1))


def start(db: Session, job: Job) -> None:
    job.status, job.attempts, job.started_at, job.error = "running", job.attempts + 1, _now(), None
    db.commit()


def set_progress(db: Session, job: Job, stage: str, done: int, of: int, message: str) -> None:
    """Record progress and commit at once, so polling requests see it."""
    job.progress = {"stage": stage, "done": done, "of": of, "message": message}
    db.commit()
    trace.write("job_stage", stage=stage, done=done, of=of, message=message)


def finish(db: Session, job: Job) -> None:
    job.status, job.finished_at = "done", _now()
    db.commit()


def fail(db: Session, job: Job, message: str) -> None:
    job.status, job.finished_at, job.error = "failed", _now(), message[:300]
    db.commit()


def job_out(job: Job) -> dict:
    return {"id": job.id, "type": job.type, "goal_id": job.goal_id, "status": job.status, "attempts": job.attempts,
            "progress": job.progress or {}, "error": job.error,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None}


def recover_interrupted(bind) -> int:
    """At API start (one worker): jobs still queued/running were cut off. Mark them and their roadmap goals failed."""
    with Session(bind) as db:
        jobs = list(db.scalars(select(Job).where(Job.status.in_(ACTIVE))))
        for job in jobs:
            job.status, job.error, job.finished_at = "failed", INTERRUPTED, _now()
        goal_ids = [j.goal_id for j in jobs if j.goal_id is not None and j.type == "build_curriculum"]
        if goal_ids:
            db.execute(update(Goal).where(Goal.id.in_(goal_ids), Goal.curriculum_status == "building")
                       .values(curriculum_status="failed"))
        db.commit()
        return len(jobs)
