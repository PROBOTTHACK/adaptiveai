"""Request bodies (responses are plain dicts built in routers.py)."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class LoginIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ProfileIn(BaseModel):
    """Optional learner profile used to personalise the path and question level (live mode)."""
    level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    background: str = Field("", max_length=300)
    aims: str = Field("", max_length=300)


class GoalIn(BaseModel):
    """Exactly one of: `cluster_id` (MERN track, deadline required) or `goal_text` (free-text roadmap goal; the
    deadline is optional, a duration in the text or 12 weeks is used without it)."""
    cluster_id: str | None = None
    goal_text: str | None = Field(None, min_length=3, max_length=300)
    deadline: date | None = None
    weekly_hours: float = Field(gt=0, le=80)
    profile: ProfileIn = Field(default_factory=ProfileIn)

    @model_validator(mode="after")
    def _one_kind(self):
        if (self.cluster_id is None) == (self.goal_text is None):
            raise ValueError("give either cluster_id or goal_text")
        if self.cluster_id is not None and self.deadline is None:
            raise ValueError("deadline is required for a track goal")
        if self.goal_text is not None and not self.goal_text.strip():
            raise ValueError("goal_text is empty")
        return self


class DiagnosticIn(BaseModel):
    answers: dict[str, int]


class SubmitIn(BaseModel):
    attempt_id: int
    answers: dict[str, int]


class LessonDoneIn(BaseModel):
    minutes_spent: int = Field(0, ge=0, le=600)


class ReplanIn(BaseModel):
    decision_id: int
