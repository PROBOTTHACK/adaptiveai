"""Path Controller agent (FULL_SPEC 2.7 + 6.4, M8a): AI root-cause diagnosis after a failed topic test.

Only consulted when the decision table already chose a branch (live mode). Router task `root_cause` proposes which
concepts explain the errors: candidate refs (direct prerequisites, this topic's weak subtopics) or up to 2 new
micro-concepts. `engine/path_control.validate_root_causes` checks the proposal; anything unusable -> the heuristic
items. The prompt carries the topic, wrong question stems (no answer keys), scores and the learner's level, never the
learner. The agent never decides pass/fail, branching or merging: Python already did.
"""
import logging

from pydantic import BaseModel, Field, model_validator

from app import config
from app.agents import AgentResult
from app.engine import path_control as rules
from app.llm import router

log = logging.getLogger(__name__)
SYSTEM = ("You diagnose why a learner failed a topic test in a tutoring app. Output ONLY valid JSON matching the given "
          "shape. No prose, no markdown fences. Prefer the listed candidate concepts; propose a new micro-concept only "
          "when no candidate explains the mistakes.")


class RootCause(BaseModel):
    ref: str = Field(pattern=r"^(node:[a-z0-9_]+|sub:[a-z0-9_]+:s\d+|new:[a-z0-9_]+)$", max_length=130)
    title: str | None = Field(None, max_length=60)
    why: str = Field(min_length=3, max_length=400)

    @model_validator(mode="after")
    def _new_needs_title(self):
        if self.ref.startswith("new:") and not (self.title or "").strip():
            raise ValueError("a new concept needs a title")
        return self


class RootCauses(BaseModel):
    """Context-free checks; whether a ref is one of the candidates is checked by `validate_root_causes`."""
    root_causes: list[RootCause] = Field(min_length=1, max_length=config.MAX_BRANCH_ITEMS)
    branch_order: list[str] = Field(default_factory=list, max_length=config.MAX_BRANCH_ITEMS)
    learner_note: str = Field("", max_length=400)

    @model_validator(mode="after")
    def _consistent(self):
        refs = [c.ref for c in self.root_causes]
        if len(set(refs)) != len(refs):
            raise ValueError("duplicate root cause")
        if sum(r.startswith("new:") for r in refs) > config.BRANCH_MAX_NEW:
            raise ValueError(f"at most {config.BRANCH_MAX_NEW} new concepts")
        if self.branch_order and sorted(self.branch_order) != sorted(refs):
            raise ValueError("branch_order must list every root cause once")
        return self


def _prompt(topic: dict, scores: dict[str, float], wrong: list[str], cands: dict[str, dict], level: str) -> str:
    subs = {s["key"]: s["title"] for s in topic["subtopics"]}
    score_lines = "\n".join(f"- {subs.get(k, k)}: {round(v * 100)}%" for k, v in scores.items())
    stems = "\n".join(f"- {s[:200]}" for s in wrong[:5]) or "- (none recorded)"
    cand_lines = "\n".join(f"- {ref}: {c['title']}" for ref, c in cands.items())
    return (f"Topic: {topic['title']}\nLearner level: {level}\nScores by subtopic:\n{score_lines}\n"
            f"Questions answered wrong:\n{stems}\nCandidate concepts (use these refs exactly):\n{cand_lines}\n"
            f"Pick 1-{config.MAX_BRANCH_ITEMS} root causes. A new micro-concept uses ref \"new:<snake_case>\" and a "
            f"title of at most 60 characters (at most {config.BRANCH_MAX_NEW} new ones). branch_order lists the refs "
            "in the order to study them. learner_note: one or two encouraging sentences for the learner.\n"
            'Shape: {"root_causes": [{"ref": str, "title": str or null, "why": str}], "branch_order": [str], '
            '"learner_note": str}')


def diagnose(topic: dict, scores: dict[str, float], wrong: list[str], cands: dict[str, dict], level: str,
             fallback: list[dict], mode: str | None = None) -> AgentResult:
    """AgentResult(data={items, learner_note}, source=provider | 'heuristic', rationale)."""
    if (mode or config.LLM_MODE) == "live" and cands:
        try:
            res = router.generate("root_cause", router.messages(SYSTEM, _prompt(topic, scores, wrong, cands, level)),
                                  RootCauses, mode="live", agent="path_controller")
            if res.data:
                items = rules.validate_root_causes(res.data, cands)
                note = res.data.get("learner_note", "").strip()
                return AgentResult({"items": items, "learner_note": note}, res.source,
                                   "; ".join(f"{i['title']}: {i['why']}" for i in items)[:1000])
        except ValueError as e:
            log.warning("root_cause proposal rejected: %s", e)
        except Exception:  # never surface raw LLM errors
            log.exception("root_cause crashed")
    return AgentResult({"items": fallback, "learner_note": ""}, "heuristic",
                       "; ".join(f"{i['title']}: {i['why']}" for i in fallback)[:1000])
