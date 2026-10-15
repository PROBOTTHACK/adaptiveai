"""Progress and deadline pacing for the dashboard (main items only)."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.models import Goal, PathItem


def pacing_status(remaining_items: int, deadline: date, weekly_hours: float, today: date) -> dict:
    """remaining * 2h vs weeks_left * weekly_hours, weeks_left = max(days_left, 1) / 7."""
    weeks_left = max((deadline - today).days, 1) / 7
    needed = remaining_items * config.HOURS_PER_ITEM
    available = weeks_left * weekly_hours
    return {"remaining_items": remaining_items, "hours_needed": needed, "hours_available": round(available, 1),
            "weeks_left": round(weeks_left, 2), "status": "on_track" if needed <= available else "behind"}


def goal_pacing(db: Session, goal: Goal, today: date | None = None) -> dict:
    """Pacing plus % of main items passed."""
    statuses = list(db.scalars(select(PathItem.status).where(PathItem.goal_id == goal.id, PathItem.kind == "main")))
    passed = statuses.count("passed")
    result = pacing_status(len(statuses) - passed, goal.deadline, goal.weekly_hours, today or date.today())
    result["progress_pct"] = round(100 * passed / len(statuses)) if statuses else 100
    return result
