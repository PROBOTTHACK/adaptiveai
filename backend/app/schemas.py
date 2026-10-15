"""Request bodies (responses are plain dicts built in routers.py)."""
from datetime import date

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class GoalIn(BaseModel):
    cluster_id: str
    deadline: date
    weekly_hours: float = Field(gt=0, le=80)


class DiagnosticIn(BaseModel):
    answers: dict[str, int]


class SubmitIn(BaseModel):
    attempt_id: int
    answers: dict[str, int]
