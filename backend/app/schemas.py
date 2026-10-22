"""Request bodies (responses are plain dicts built in routers.py)."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ProfileIn(BaseModel):
    """Optional learner profile used to personalise the path and question level (live mode)."""
    level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    background: str = Field("", max_length=300)
    aims: str = Field("", max_length=300)


class GoalIn(BaseModel):
    cluster_id: str
    deadline: date
    weekly_hours: float = Field(gt=0, le=80)
    profile: ProfileIn = Field(default_factory=ProfileIn)


class DiagnosticIn(BaseModel):
    answers: dict[str, int]


class SubmitIn(BaseModel):
    attempt_id: int
    answers: dict[str, int]
