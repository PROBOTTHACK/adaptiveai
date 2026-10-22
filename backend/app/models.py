"""ORM models (SPEC section 5)."""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)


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
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
