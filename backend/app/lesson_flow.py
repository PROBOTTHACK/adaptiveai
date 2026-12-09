"""Roadmap lessons (M7): a topic's syllabus, its lessons and lesson progress; the gate's 80% rule.

Mock mode builds the heuristic syllabus and template lessons synchronously. Live mode builds them in background jobs
(`build_syllabus`, `build_lesson`) and the API answers {status: "preparing", job_id} meanwhile; the next lesson is
prefetched. A lesson whose live build already ran without a stored result is served as the template lesson.
"""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, jobs, node_flow, questions
from app.agents import assessment, content, deepdive
from app.engine import node_assessment as rules
from app.engine import syllabus as srules
from app.models import Goal, LessonProgress, Node, NodeState

OPEN_FIRST = "Open the topic first: test out of it or start learning."
PREPARING = "Preparing your lessons. This usually takes under a minute."


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _level(goal: Goal) -> str:
    return questions.level_of(goal.profile)


def _live() -> bool:
    return config.LLM_MODE == "live"


def full_syllabus(db: Session, goal: Goal, topic: dict, build: bool = True) -> tuple[list[dict] | None, int | None]:
    """(lessons, None) when available; in live mode without one: (None, job id of the queued build) if `build`."""
    level = _level(goal)
    got = deepdive.stored(db, goal.id, topic["key"], level)
    if got is not None:
        return got, None
    if not _live():
        return deepdive.warm(db, goal.id, topic, topic["est_hours"], goal.weekly_hours, level), None
    if not build:
        return None, None
    job = jobs.enqueue_next(db, "build_syllabus", f"build_syllabus:{goal.id}:{topic['key']}:{level}", goal.id,
                            {"node_id": topic["id"], "level": level})
    db.commit()
    return None, (job.id if job.status in jobs.ACTIVE else None)


def queue_syllabus(db: Session, goal: Goal, topic: dict) -> list[int]:
    """When a topic opens: live mode queues its syllabus build (mock builds it on first view)."""
    if not _live() or topic["kind"] == "project":
        return []
    _, job_id = full_syllabus(db, goal, topic)
    return [job_id] if job_id else []


def _progress(db: Session, goal_id: int, node_id: int) -> dict[str, LessonProgress]:
    rows = db.scalars(select(LessonProgress).where(LessonProgress.goal_id == goal_id, LessonProgress.node_id == node_id))
    return {r.lesson_key: r for r in rows}


def _status(state: NodeState) -> str:
    """A paused topic keeps the lesson list of the status it returns to (M8a)."""
    return (state.paused_from or "open") if state.status == "paused" else state.status


def counts(db: Session, goal: Goal, topic: dict, state: NodeState) -> dict | None:
    """{done, total, gate_at} over the lessons the learner should do; None while there is no syllabus."""
    if topic["kind"] == "project" or state.status in ("locked", "pending_diagnostic"):
        return None
    lessons, _ = full_syllabus(db, goal, topic, build=False)
    if lessons is None:
        return None
    listed = srules.for_status(lessons, _status(state), state.weak_subtopics or [])
    rows = _progress(db, goal.id, topic["id"])
    done = sum(1 for x in listed if x["key"] in rows and rows[x["key"]].status == "completed")
    return {"done": done, "total": len(listed), "gate_at": srules.gate_at(len(listed))}


def gate_ready(db: Session, goal: Goal, topic: dict, state: NodeState) -> tuple[bool, str]:
    c = counts(db, goal, topic, state)
    if c is None:
        return False, PREPARING
    left = c["gate_at"] - c["done"]
    if left > 0:
        return False, f"Complete {left} more {'lesson' if left == 1 else 'lessons'} first: the topic test opens at " \
                      f"{c['gate_at']} of {c['total']}."
    return True, ""


def _topic(db: Session, node: Node, allow_done: bool = True):
    goal, cur, topic, state, _, _ = node_flow.topic_for(db, node)
    if topic["kind"] == "project":
        raise node_flow.FlowError("Projects have no lessons: build it and mark it done.")
    allowed = rules.LEARNING + ("paused",) + (rules.DONE if allow_done else ())
    if state.status not in allowed:
        raise node_flow.FlowError(OPEN_FIRST)
    return goal, cur, topic, state


def syllabus_out(db: Session, node: Node) -> tuple[dict, list[int]]:
    goal, _, topic, state = _topic(db, node)
    lessons, job_id = full_syllabus(db, goal, topic)
    if lessons is None:
        return {"status": "preparing", "job_id": job_id, "message": PREPARING}, [job_id] if job_id else []
    listed = srules.for_status(lessons, _status(state), state.weak_subtopics or [])
    rows = _progress(db, goal.id, node.id)
    titles = {s["key"]: s["title"] for s in topic["subtopics"]}
    items = [{**x, "subtopic_title": titles.get(x["subtopic"]), "started": x["key"] in rows,
              "done": x["key"] in rows and rows[x["key"]].status == "completed"} for x in listed]
    c = counts(db, goal, topic, state)
    db.commit()
    return {"status": "ready", "lessons": items, **c}, []


def _lesson_job(db: Session, goal: Goal, scope: str, topic: dict, lesson: dict) -> object | None:
    """Live: the build_lesson job for a lesson without stored content (None when it is stored)."""
    level = _level(goal)
    if content.latest(db, scope, topic["key"], lesson["key"], level) is not None:
        return None
    return jobs.enqueue_next(db, "build_lesson", f"build_lesson:{scope}:{topic['key']}:{lesson['key']}:{level}",
                             goal.id, {"node_id": topic["id"], "lesson_key": lesson["key"], "level": level,
                                       "scope": scope})


def lesson_out(db: Session, node: Node, lesson_key: str) -> tuple[dict, list[int]]:
    """One lesson with its sources (or preparing). Starting to read marks it started; live mode prefetches the next."""
    goal, cur, topic, state = _topic(db, node)
    lessons, job_id = full_syllabus(db, goal, topic)
    if lessons is None:
        return {"status": "preparing", "job_id": job_id, "message": PREPARING}, [job_id] if job_id else []
    lesson = next((x for x in lessons if x["key"] == lesson_key), None)
    if lesson is None:
        raise LookupError("lesson not found")
    listed = srules.for_status(lessons, _status(state), state.weak_subtopics or [])
    keys = [x["key"] for x in listed]
    i = keys.index(lesson_key) if lesson_key in keys else -1
    nav = {"prev_key": keys[i - 1] if i > 0 else None, "next_key": keys[i + 1] if 0 <= i < len(keys) - 1 else None}
    rows = _progress(db, goal.id, node.id)
    if lesson_key not in rows:
        db.add(LessonProgress(goal_id=goal.id, node_id=node.id, lesson_key=lesson_key, status="started"))
    scope, level = assessment.scope_for(goal, cur), _level(goal)
    meta = {"lesson_meta": lesson, "done": lesson_key in rows and rows[lesson_key].status == "completed", **nav}
    job_ids: list[int] = []
    if not _live():
        out = content.get_lesson(db, scope, topic, lesson, level, mode="mock")
        db.commit()
        return {"status": "ready", **out, **meta}, []
    job = _lesson_job(db, goal, scope, topic, lesson)
    if nav["next_key"]:  # prefetch (FULL_SPEC section 9)
        nxt = _lesson_job(db, goal, scope, topic, next(x for x in lessons if x["key"] == nav["next_key"]))
        if nxt is not None and nxt.status in jobs.ACTIVE:
            job_ids.append(nxt.id)
    db.commit()
    if job is not None and job.status in jobs.ACTIVE:
        return {"status": "preparing", "job_id": job.id, "message": "Writing this lesson from its sources…"}, \
            [job.id] + job_ids
    if job is not None:  # built already but nothing usable was stored: the template lesson
        return {"status": "ready", **content.payload(content.template_lesson(topic, lesson), [], False, "template",
                                                      lesson), **meta}, job_ids
    out = content.get_lesson(db, scope, topic, lesson, level, mode="live")
    return {"status": "ready", **out, **meta}, job_ids


def complete(db: Session, node: Node, lesson_key: str, minutes: int) -> dict:
    goal, _, topic, state = _topic(db, node)
    lessons, _ = full_syllabus(db, goal, topic, build=False)
    if lessons is None or lesson_key not in {x["key"] for x in lessons}:
        raise LookupError("lesson not found")
    row = _progress(db, goal.id, node.id).get(lesson_key)
    if row is None:
        row = LessonProgress(goal_id=goal.id, node_id=node.id, lesson_key=lesson_key)
        db.add(row)
    row.status, row.completed_at = "completed", row.completed_at or _now()
    row.minutes_spent = max(0, min(int(minutes or 0), 600))
    db.flush()
    c = counts(db, goal, topic, state)
    ready, _ = gate_ready(db, goal, topic, state)
    db.commit()
    return {**c, "can_gate": ready and state.status in rules.LEARNING}


# --- job handlers (called by agents/orchestrator.py) ---

def build_syllabus_job(db: Session, node: Node, level: str) -> list[int]:
    goal, cur, topic, _, _, _ = node_flow.topic_for(db, node)
    deepdive.warm(db, goal.id, topic, topic["est_hours"], goal.weekly_hours, level, mode="live")
    lessons = deepdive.stored(db, goal.id, topic["key"], level) or []
    first = _lesson_job(db, goal, assessment.scope_for(goal, cur), topic, lessons[0]) if lessons else None
    db.commit()
    return [first.id] if first is not None and first.status in jobs.ACTIVE else []


def build_lesson_job(db: Session, node: Node, lesson_key: str, level: str, scope: str) -> None:
    goal, _, topic, _, _, _ = node_flow.topic_for(db, node)
    lessons = deepdive.stored(db, goal.id, topic["key"], level) or []
    lesson = next((x for x in lessons if x["key"] == lesson_key), None)
    if lesson is None:
        raise ValueError("This lesson is no longer part of the topic.")
    content.get_lesson(db, scope, topic, lesson, level, mode="live")
