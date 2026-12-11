"""ORM models (SPEC section 5)."""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """A learner. Accounts made since the auth change sign in with email + password (`name` = the email then);
    older name-only rows have no email and can't sign in until `scripts/claim_user.py` gives them one."""
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True, unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    display_name: Mapped[str] = mapped_column(String(80), default="", server_default="")
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=_now)

    @property
    def shown_name(self) -> str:
        return self.display_name or self.name


class AuthSession(Base):
    """A signed-in browser or client: only the token's sha256 is stored, so a leaked database holds no usable token."""
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Goal(Base):
    __tablename__ = "goals"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    cluster_id: Mapped[str] = mapped_column(String(40))
    deadline: Mapped[date] = mapped_column(Date)
    weekly_hours: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | completed
    diagnostic: Mapped[list] = mapped_column(JSON, default=list)  # full questions incl. answers (server only)
    diagnostic_done: Mapped[bool] = mapped_column(Boolean, default=False)
    profile: Mapped[dict] = mapped_column(JSON, default=dict)  # {level, background, aims} from the goal form
    plan_source: Mapped[str] = mapped_column(String(40), default="standard")  # standard | <provider that planned it>
    plan_rationale: Mapped[str] = mapped_column(String(1000), default="")
    # M3: "track" = Lite MERN cluster goal (full learning flow) | "roadmap" = free-text goal (roadmap only until M6).
    kind: Mapped[str] = mapped_column(String(20), default="track", server_default="track")
    goal_text: Mapped[str] = mapped_column(String(300), default="", server_default="")
    parsed: Mapped[dict] = mapped_column(JSON, default=dict, server_default=text("'{}'"))  # parsed goal {role, template, horizon_weeks, ...}
    curriculum_status: Mapped[str] = mapped_column(String(20), default="ready", server_default="ready")
    horizon_weeks: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Mastery(Base):
    __tablename__ = "mastery"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"))
    concept_id: Mapped[str] = mapped_column(String(40))
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    mastered: Mapped[bool] = mapped_column(Boolean, default=False)


class Branch(Base):
    __tablename__ = "branches"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"))
    parent_item_id: Mapped[int] = mapped_column(ForeignKey("path_items.id"))
    depth: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | resolved


class PathItem(Base):
    __tablename__ = "path_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"))
    concept_id: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10), default="main")  # main | branch
    status: Mapped[str] = mapped_column(String(20), default="locked")  # locked|available|in_progress|passed|paused
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)
    depth: Mapped[int] = mapped_column(Integer, default=0)

    branch: Mapped[Branch | None] = relationship(foreign_keys=[branch_id])


class ModuleContent(Base):
    __tablename__ = "module_content"
    concept_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    content: Mapped[dict] = mapped_column(JSON)
    served_by: Mapped[str] = mapped_column(String(40))


class QuestionPool(Base):
    """LLM-generated MCQs per (concept, level), incl. answers (server only). Only real LLM pools are stored."""
    __tablename__ = "question_pools"
    concept_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    level: Mapped[str] = mapped_column(String(20), primary_key=True)
    questions: Mapped[list] = mapped_column(JSON)
    served_by: Mapped[str] = mapped_column(String(40))


class TestAttempt(Base):
    __tablename__ = "test_attempts"
    __test__ = False  # not a pytest class
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("path_items.id"))
    questions: Mapped[list] = mapped_column(JSON)  # full questions incl. correct_index (server only)
    responses: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    overall: Mapped[float | None] = mapped_column(Float, nullable=True)
    concept_scores: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Certificate(Base):
    __tablename__ = "certificates"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"))
    cluster_id: Mapped[str] = mapped_column(String(40))
    public_id: Mapped[str] = mapped_column(String(32), unique=True)
    title: Mapped[str | None] = mapped_column(String(120), nullable=True)  # M8c: roadmap role; None = track cluster
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# --- Per-goal concept graph (FULL_SPEC section 4, M1). The engine reads it through graph_store.GraphView. ---

class Curriculum(Base):
    """One version of a goal's concept graph. Exactly one active version per goal."""
    __tablename__ = "curricula"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    role: Mapped[str] = mapped_column(String(120))
    rationale: Mapped[str] = mapped_column(String(2000), default="")
    source: Mapped[str] = mapped_column(String(60))  # template:<name> | heuristic | <provider>/<model>
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    warnings: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))  # honest notes from validate_curriculum (M3)
    sources: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))  # [{url, title}] (M5)
    evidence_kind: Mapped[str] = mapped_column(String(10), default="none", server_default="none")  # web|sample|none


class Node(Base):
    """A main node of a curriculum (Lite template: one MERN concept). `key` is unique within its curriculum."""
    __tablename__ = "nodes"
    __table_args__ = (UniqueConstraint("curriculum_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    curriculum_id: Mapped[int] = mapped_column(ForeignKey("curricula.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(300), default="")
    est_hours: Mapped[float] = mapped_column(Float, default=0.0)
    priority: Mapped[str] = mapped_column(String(20), default="must_have")  # must_have | nice_to_have
    week_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    week_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    kind: Mapped[str] = mapped_column(String(20), default="topic", server_default="topic")  # topic | project
    position: Mapped[int] = mapped_column(Integer)


class NodeEdge(Base):
    """`node_id` requires `prereq_node_id` (same curriculum). `position` keeps the declared prereq order (tests draw
    questions from the first prerequisites)."""
    __tablename__ = "node_edges"
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id"), primary_key=True)
    prereq_node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0)


class Subtopic(Base):
    __tablename__ = "subtopics"
    __table_args__ = (UniqueConstraint("node_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer)


# --- LLM call log (FULL_SPEC section 4/7, M2). One row per llm.router.generate call; never exposed raw to the UI. ---

class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("goals.id"), nullable=True, index=True)
    agent: Mapped[str] = mapped_column(String(40))
    task: Mapped[str] = mapped_column(String(40))
    provider: Mapped[str] = mapped_column(String(40))  # provider name | mock | none (no provider answered)
    model: Mapped[str] = mapped_column(String(120), default="")
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(String(80), nullable=True)  # short code, never a provider message
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LlmRequest(Base):
    """One real HTTP request to a provider (each model on its own, fallbacks and repairs included). Written by
    `llm/requests_log.py` in its own session; no prompt, response or learner data. `goal_id` is a plain number (no
    foreign key): MERN-track lessons and shared role packs have none."""
    __tablename__ = "llm_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120), default="")
    task: Mapped[str] = mapped_column(String(40), default="")
    agent: Mapped[str] = mapped_column(String(40), default="")
    goal_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    attempt: Mapped[str] = mapped_column(String(10), default="first")  # first | repair
    status: Mapped[int | None] = mapped_column(Integer, nullable=True)  # HTTP status, None when no answer came
    outcome: Mapped[str] = mapped_column(String(30))  # ok | invalid | http_<code> | http_429 | http_5xx | timeout | network
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)


# --- Background jobs (FULL_SPEC section 9, M4). Run by agents/orchestrator.run_job; polled via GET /jobs/{id}. ---

class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("goals.id"), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(40))
    key: Mapped[str] = mapped_column(String(120), unique=True)  # "<type>:<target>:<version>": re-enqueueing is safe
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued | running | done | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    progress: Mapped[dict] = mapped_column(JSON, default=dict)  # {stage, done, of, message}
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)  # learner-safe text, never a provider message
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebCache(Base):
    """Search results cached per provider + query (FULL_SPEC section 8, M5); stale after `web.CACHE_TTL`."""
    __tablename__ = "web_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256 of provider|query|n
    provider: Mapped[str] = mapped_column(String(20))
    query: Mapped[str] = mapped_column(String(200))
    hits: Mapped[list] = mapped_column(JSON, default=list)  # [{url, title, content}]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# --- Roadmap topic assessment (FULL_SPEC 2.5 + section 3, M6) ---

class NodeState(Base):
    """Where a learner stands on one roadmap topic: locked | pending_diagnostic | open | partial | skipped | passed."""
    __tablename__ = "node_states"
    __table_args__ = (UniqueConstraint("goal_id", "node_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="locked")
    weak_subtopics: Mapped[list] = mapped_column(JSON, default=list)  # subtopic keys
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    paused_from: Mapped[str | None] = mapped_column(String(20), nullable=True)  # M8a: status to return to on merge


class NodeAttempt(Base):
    """One diagnostic or gate test on a topic. `questions` include answers: never sent before submit."""
    __tablename__ = "node_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # diagnostic | gate | branch
    remedial_item_id: Mapped[int | None] = mapped_column(ForeignKey("remedial_items.id"), nullable=True)  # branch
    questions: Mapped[list] = mapped_column(JSON)
    responses: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    per_subtopic: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)
    review: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # the spaced-review question's result (gate)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NodeQuestionPool(Base):
    """Generated + verified MCQs for a topic (scope template:<name> is shared by learners; cur:<id> is one roadmap)."""
    __tablename__ = "node_question_pools"
    scope: Mapped[str] = mapped_column(String(60), primary_key=True)
    node_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    level: Mapped[str] = mapped_column(String(20), primary_key=True)
    questions: Mapped[list] = mapped_column(JSON)
    served_by: Mapped[str] = mapped_column(String(40))
    verified_by: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# --- Roadmap lessons (FULL_SPEC 2.3 + 2.4, M7) ---

class NodeSyllabus(Base):
    """A topic's daily lessons (DeepDive Agent), shared like question pools: scope template:<name> or cur:<id>."""
    __tablename__ = "node_syllabi"
    scope: Mapped[str] = mapped_column(String(60), primary_key=True)
    node_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    level: Mapped[str] = mapped_column(String(20), primary_key=True)
    lessons: Mapped[list] = mapped_column(JSON)
    served_by: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LessonContent(Base):
    """A composed lesson (Content Agent). Only real LLM lessons are stored; page text never is, only sources."""
    __tablename__ = "lesson_contents"
    scope: Mapped[str] = mapped_column(String(60), primary_key=True)
    node_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    lesson_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    level: Mapped[str] = mapped_column(String(20), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    content: Mapped[dict] = mapped_column(JSON)
    sources: Mapped[list] = mapped_column(JSON, default=list)  # [{title, url, contributed}]
    grounded: Mapped[bool] = mapped_column(Boolean, default=False)
    served_by: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LessonProgress(Base):
    __tablename__ = "lesson_progress"
    __table_args__ = (UniqueConstraint("goal_id", "node_id", "lesson_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id"), index=True)
    lesson_key: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), default="started")  # started | completed
    minutes_spent: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# --- Path Controller (FULL_SPEC 2.7 + section 6, M8a) ---

class RemedialItem(Base):
    """One remedial step: a mini-lesson + a short test. `ref` names the concept (node:<key> | sub:<node>:<s> |
    new:<slug>); at most one open item per goal and ref, so topics failing on the same concept share it."""
    __tablename__ = "remedial_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    ref: Mapped[str] = mapped_column(String(130))
    kind: Mapped[str] = mapped_column(String(20))  # prereq | subtopic | new | review
    title: Mapped[str] = mapped_column(String(120))
    node_key: Mapped[str] = mapped_column(String(60))  # whose question pool / lesson scope it uses
    subtopic_key: Mapped[str | None] = mapped_column(String(20), nullable=True)
    lesson: Mapped[dict] = mapped_column(JSON)  # syllabus-shaped lesson entry for the Content Agent
    why: Mapped[str] = mapped_column(String(400), default="")
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | passed | pruned
    lesson_done: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(40), default="heuristic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RemedialLink(Base):
    """Topic `node_id` is paused until item `item_id` is passed or pruned."""
    __tablename__ = "remedial_links"
    item_id: Mapped[int] = mapped_column(ForeignKey("remedial_items.id"), primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("nodes.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0)


class Decision(Base):
    """Why-log of agent decisions (FULL_SPEC section 4): what was decided, by what source, and why."""
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    agent: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(40))
    input_digest: Mapped[str] = mapped_column(String(64), default="")
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(String(60), default="heuristic")
    rationale: Mapped[str] = mapped_column(String(1000), default="")
    accepted: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# --- Learner Monitor (FULL_SPEC 2.6 + 6.6, M8b) ---

class LearnerSignal(Base):
    """Monitor output per goal and day: kind pace (one snapshot a day), coach (the day's note) or an event
    (behind, ahead, struggling, idle)."""
    __tablename__ = "learner_signals"
    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    node_id: Mapped[int | None] = mapped_column(ForeignKey("nodes.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    day: Mapped[date] = mapped_column(Date)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
