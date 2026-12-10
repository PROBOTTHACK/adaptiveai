"""Topic Deep-Dive Agent (FULL_SPEC 2.3, M7): breaks one roadmap topic into daily lessons.

Live: router task `node_syllabus` proposes lessons (prompt: topic title, summary, subtopics, level, daily minutes; never
the learner). `engine/syllabus.validate_syllabus` checks and sizes the proposal; anything unusable falls back to the
heuristic syllabus (one lesson per subtopic, mini-projects, a closing practice lesson). Mock mode: heuristic only.

A syllabus is stored per goal (`node_syllabi.scope = goal:<id>`): it is sized to that learner's daily time, and its lesson
keys must stay stable because lesson progress refers to them. Whatever is served first is kept (heuristic included).
"""
import logging

from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.agents import AgentResult
from app.engine import syllabus as rules
from app.llm import router
from app.models import NodeSyllabus

log = logging.getLogger(__name__)
SYSTEM = ("You plan daily lessons for one topic of a learner's roadmap. Output ONLY valid JSON matching the given "
          "shape. No prose, no markdown fences.")


class LessonPlan(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=160)
    subtopic: int | None = Field(None, ge=1, le=8)
    objectives: list[str] = Field(min_length=3, max_length=5)
    est_minutes: float = Field(gt=0, le=240)
    kind: str = Field(pattern="^(lesson|practice|project|review)$")
    search_queries: list[str] = Field(min_length=2, max_length=3)


class SyllabusPlan(BaseModel):
    lessons: list[LessonPlan] = Field(min_length=2, max_length=rules.MAX_LESSONS)


def scope_for_goal(goal_id: int) -> str:
    return f"goal:{goal_id}"


def _prompt(topic: dict, est_hours: float, daily: int, level: str) -> str:
    subs = "\n".join(f"{i}. {s['title']}" for i, s in enumerate(topic["subtopics"], 1))
    return (f"Topic: {topic['title']}\nSummary: {topic.get('summary', '')[:300]}\nLevel: {level}\n"
            f"Planned time: about {round(est_hours * 60)} minutes in total; at most {daily} minutes per day.\n"
            f"Subtopics:\n{subs}\n"
            f"Write 3-{rules.MAX_LESSONS} daily lessons in learning order. Every subtopic needs at least one lesson of "
            'kind "lesson" (give its number in `subtopic`); add practice, a small project every ~5 lessons and '
            "review lessons where useful (their `subtopic` may be null). Each lesson: 3 concrete objectives, minutes, "
            "and 2 web search queries that would find good teaching material for it.\n"
            'Shape: {"lessons": [{"key": snake_case str, "title": str, "subtopic": int or null, "objectives": [str, '
            'str, str], "est_minutes": number, "kind": "lesson"|"practice"|"project"|"review", '
            '"search_queries": [str, str]}]}')


def build(topic: dict, est_hours: float, weekly_hours: float, level: str, mode: str | None = None) -> AgentResult:
    """AgentResult(data=validated lessons, source=provider | 'heuristic', rationale)."""
    daily = rules.daily_minutes(weekly_hours)
    if (mode or config.LLM_MODE) == "live":
        try:
            res = router.generate("node_syllabus", router.messages(SYSTEM, _prompt(topic, est_hours, daily, level)),
                                  SyllabusPlan, mode="live", agent="deepdive")
            if res.data:
                lessons = rules.validate_syllabus(res.data["lessons"], topic, est_hours, daily)
                return AgentResult(lessons, res.source, f"{len(lessons)} lessons planned by {res.source}")
        except ValueError as e:  # the proposal broke a rule: use the heuristic
            log.warning("node_syllabus proposal rejected: %s", e)
        except Exception:  # never surface raw LLM errors
            log.exception("node_syllabus crashed")
    lessons = rules.heuristic_syllabus(topic, est_hours, daily)
    return AgentResult(lessons, "heuristic", f"{len(lessons)} lessons, one per subtopic plus practice")


def stored(db: Session, goal_id: int, node_key: str, level: str) -> list[dict] | None:
    row = db.get(NodeSyllabus, (scope_for_goal(goal_id), node_key, level))
    return list(row.lessons) if row else None


def warm(db: Session, goal_id: int, topic: dict, est_hours: float, weekly_hours: float, level: str,
         mode: str | None = None) -> list[dict]:
    """The goal's syllabus for this topic, built and stored if missing. Commits."""
    existing = stored(db, goal_id, topic["key"], level)
    if existing is not None:
        return existing
    db.commit()  # never hold SQLite's write lock across the LLM call
    res = build(topic, est_hours, weekly_hours, level, mode)
    db.add(NodeSyllabus(scope=scope_for_goal(goal_id), node_key=topic["key"], level=level, lessons=res.data,
                        served_by=res.source[:40]))
    try:
        db.commit()
    except IntegrityError:  # stored concurrently: keep the first
        db.rollback()
        return stored(db, goal_id, topic["key"], level)
    return res.data
