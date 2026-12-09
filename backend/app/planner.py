"""Live-mode LLM proposals for the engine: a personalised path order and which prerequisites a branch reviews.

Never decides state. The engine validates every proposal (path_builder.validate_plan, branching.review_concepts) and
falls back to its deterministic rules on None. Mock mode / any failure -> None. Sends concept ids/names, scores,
wrong question texts and the learner's profile (level, background, aims) — never the user's name or id.
"""
import logging

from pydantic import BaseModel, Field

from app import config
from app.llm import router
from app.engine import graph

log = logging.getLogger(__name__)
SYSTEM = ("You are the curriculum planner of a MERN-stack tutoring app. Output ONLY valid JSON matching the given shape. "
          "Use only concept ids from the list you are given. No prose, no markdown fences.")


class PathPlan(BaseModel):
    concepts: list[str] = Field(min_length=1, max_length=40)
    rationale: str = Field(min_length=1, max_length=1000)


class ReviewPick(BaseModel):
    review: list[str] = Field(max_length=10)


def _catalog(ids: list[str]) -> str:
    return "\n".join(f"- {c}: {graph.concept_name(c)} (requires: {', '.join(graph.prereqs(c)) or 'nothing'})" for c in ids)


def _profile(profile: dict) -> str:
    level = profile.get("level") if profile.get("level") in config.LEVELS else "beginner"
    return (f"Level: {level}\nBackground: {str(profile.get('background', ''))[:300] or 'not given'}\n"
            f"Wants to build: {str(profile.get('aims', ''))[:300] or 'not given'}")


def _ask(task: str, user: str, model: type[BaseModel], mode: str | None) -> tuple[dict | None, str]:
    """Router task `path_plan` / `path_review` (budget from llm_tasks.yaml)."""
    if (mode or config.LLM_MODE) != "live":
        return None, "mock"
    try:
        res = router.generate(task, router.messages(SYSTEM, user), model, mode="live", agent="planner")
        return res.data, res.source
    except Exception:  # never surface raw LLM errors; the engine falls back
        log.exception("planner call crashed")
        return None, "template"


def propose_path(cluster_id: str, profile: dict, confidences: dict[str, float], candidates: list[str],
                 mode: str | None = None) -> tuple[list[str], str, str] | None:
    """Ordered concept ids for this learner (may omit prerequisites they likely know) + a short rationale."""
    known = [graph.concept_name(c) for c, v in confidences.items() if v >= 1.0]
    cluster = graph.clusters()[cluster_id]
    user = (f"Goal: {cluster['name']} (must include: {', '.join(cluster['concepts'])})\n{_profile(profile)}\n"
            f"Shown in the diagnostic: {', '.join(known) or 'nothing'}\n"
            f"Candidate concepts (each missed in the diagnostic):\n{_catalog(candidates)}\n"
            "Order the candidates for this learner; prerequisites before concepts that require them. Omit a candidate "
            "only when the background clearly shows the learner knows it. rationale: 1-3 sentences to the learner.\n"
            'Shape: {"concepts": [concept_id, ...], "rationale": str}')
    data, by = _ask("path_plan", user, PathPlan, mode)
    return (data["concepts"], data["rationale"], by) if data else None


def propose_review(concept_id: str, candidates: list[str], context: dict, mode: str | None = None) -> list[str] | None:
    """Up to 3 prerequisite concepts to review before retrying `concept_id`, most important first."""
    scores = ", ".join(f"{graph.concept_name(c)} {round(s * 100)}%" for c, s in context.get("scores", {}).items())
    wrong = "\n".join(f"- {q[:200]}" for q in context.get("wrong", [])[:5]) or "- none"
    user = (f"The learner failed the test of: {graph.concept_name(concept_id)}\n{_profile(context.get('profile', {}))}\n"
            f"Scores: {scores}\nQuestions answered wrong:\n{wrong}\n"
            f"Prerequisites they could review:\n{_catalog(candidates)}\n"
            "Pick 1-3 of these to review before a retry, most important first; [] if a retry alone is enough.\n"
            'Shape: {"review": [concept_id, ...]}')
    data, _ = _ask("path_review", user, ReviewPick, mode)
    return data["review"] if data else None
