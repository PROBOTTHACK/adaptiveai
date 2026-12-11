"""Curriculum Architect (FULL_SPEC 2.2, M3): free-text goal -> parsed goal -> curriculum plan -> validated roadmap.

Mock mode: heuristic goal parse + the matching role template. Live mode: router task `goal_parse` (heuristic fallback;
the deadline field always wins), then `skill_synthesis`. Every proposal goes through
`engine.curriculum.validate_curriculum`; an invalid or missing proposal falls back to the role template.
Market research (M5, `services/web.py`): sources for the role (web search in live mode with a key, else the template's
sample sources). The synthesis prompt gets only the skill counts (`engine/skills.py`), never page text, and every node's
evidence is counted by Python from the sources, never taken from the LLM.
Prompts carry the goal text and the optional profile, never the learner's name or id.
"""
import logging
import re
from datetime import date

from pydantic import BaseModel, Field, field_validator, model_validator

from app import config, role_packs, role_templates
from app.agents import AgentResult
from app.engine import skills
from app.engine.curriculum import (DEFAULT_WEEKS, MAX_WEEKS, MIN_NODES, parse_goal_heuristic, slugify,
                                   validate_curriculum)
from app.llm import router
from app.services import web

log = logging.getLogger(__name__)
PARSE_SYSTEM = ("You read a learner's career or learning goal and extract it as JSON. Output ONLY valid JSON matching "
                "the given shape. No prose, no markdown fences.")
SYNTH_SYSTEM = ("You are the curriculum architect of a tutoring app. Design a roadmap of main topics for the given goal "
                "from what employers and established curricula expect. Output ONLY valid JSON matching the given shape. "
                "No prose, no markdown fences.")


class ParsedGoal(BaseModel):
    role: str = Field(min_length=2, max_length=120)
    domain: str = Field("", max_length=120)
    horizon_weeks: int | None = Field(None, ge=1, le=MAX_WEEKS)
    level: str | None = Field(None, max_length=20)
    constraints: list[str] = Field(default_factory=list, max_length=5)


class PlanNode(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field("", max_length=600)
    prereqs: list[str] = Field(default_factory=list, max_length=10)
    est_hours: float = Field(gt=0, le=80)
    priority: str = Field(pattern="^(must_have|nice_to_have)$")
    kind: str = Field("topic", pattern="^(topic|project)$")
    subtopics: list[str] = Field(default_factory=list, max_length=8)


class CurriculumPlan(BaseModel):
    role: str = Field(min_length=2, max_length=120)
    rationale: str = Field(min_length=1, max_length=1000)
    nodes: list[PlanNode] = Field(min_length=MIN_NODES, max_length=40)

    @field_validator("nodes")
    @classmethod
    def _graph(cls, nodes: list[PlanNode]) -> list[PlanNode]:
        """Reject what the validator would reject anyway, so the router's repair attempt can fix it."""
        keys = [slugify(n.key) for n in nodes]
        if len(set(keys)) != len(keys) or not all(keys):
            raise ValueError("node keys must be unique")
        for n in nodes:
            unknown = [p for p in n.prereqs if slugify(p) not in keys]
            if unknown:
                raise ValueError(f"{n.key}: unknown prerequisites {unknown}")
        if not any(n.priority == "must_have" for n in nodes):
            raise ValueError("at least one node must be must_have")
        return nodes

    @model_validator(mode="after")
    def _no_urls_in_role(self):
        if re.search(r"https?://|www\.", self.role):
            raise ValueError("role must not contain a URL")
        return self


def _profile(profile: dict | None) -> str:
    p = profile or {}
    level = p.get("level") if p.get("level") in config.LEVELS else "beginner"
    return (f"Level: {level}\nBackground: {str(p.get('background', ''))[:300] or 'not given'}\n"
            f"Wants to build: {str(p.get('aims', ''))[:300] or 'not given'}")


def parse_goal(goal_text: str, deadline: date | None, profile: dict | None, mode: str, today: date) -> dict:
    """Heuristic parse, refined by `goal_parse` in live mode. Text/deadline durations beat the LLM's guess."""
    parsed = parse_goal_heuristic(goal_text, deadline, today)
    parsed["source"] = "heuristic"
    if mode != "live":
        return parsed
    user = (f"Goal: {goal_text[:300]}\n{_profile(profile)}\n"
            'Shape: {"role": str (job title, e.g. "AI Engineer"), "domain": str, "horizon_weeks": int or null '
            '(only if the goal names a duration), "level": "beginner"|"intermediate"|"advanced"|null, '
            '"constraints": [str]}')
    try:
        res = router.generate("goal_parse", router.messages(PARSE_SYSTEM, user), ParsedGoal, mode="live",
                              agent="curriculum")
    except Exception:  # never surface raw LLM errors; the heuristic parse stands
        log.exception("goal_parse crashed")
        return parsed
    if res.data:
        llm, from_text = res.data, parsed["template"]
        parsed["source"] = res.source
        parsed["template"] = from_text or role_templates.match_role(llm["role"])
        parsed["role"] = role_templates.role_templates()[from_text]["role"] if from_text else llm["role"][:120]
        if parsed["horizon_from"] == "default" and llm.get("horizon_weeks"):
            parsed["horizon_weeks"], parsed["horizon_from"] = int(llm["horizon_weeks"]), "llm"
    return parsed


def market_summary(docs: list[dict]) -> str:
    """What the synthesis prompt learns from research: skill names from our dictionary with counts. No source text."""
    counts = skills.count_skills(docs)
    if not counts:
        return ""
    return (f"Skills mentioned in {len(docs)} job descriptions and roadmaps for this role (counted by us):\n"
            f"{skills.frequency_table(counts, len(docs))}\n"
            "Mark skills mentioned in at least half of them must_have unless the time does not allow it.\n")


def synthesize(parsed: dict, goal_text: str, weekly_hours: float, profile: dict | None,
               market: str = "") -> AgentResult:
    """`skill_synthesis` proposal (data None when no provider returned a valid plan)."""
    user = (f"Goal: {goal_text[:300]}\nRole: {parsed['role']}\nTime: {parsed['horizon_weeks']} weeks at "
            f"{weekly_hours:g} hours/week\n{_profile(profile)}\n{market}"
            f"Write {MIN_NODES}-16 main topics in learning order. Mark what every job posting for this role expects as "
            "must_have, the rest nice_to_have; end with one capstone project (kind \"project\"). est_hours = realistic "
            "hours for a learner at this level. prereqs use keys from your own list. Keep it compact: rationale 1-2 "
            "sentences to the learner, each summary one sentence, subtopics of a few words.\n"
            'Shape: {"role": str, "rationale": str, "nodes": [{"key": snake_case str, "title": str, "summary": str '
            '(<= 200 chars), "prereqs": [key], "est_hours": number, "priority": "must_have"|"nice_to_have", '
            '"kind": "topic"|"project", "subtopics": [3-5 str]}]}')
    return router.generate("skill_synthesis", router.messages(SYNTH_SYSTEM, user), CurriculumPlan, mode="live",
                           agent="curriculum")


def _no_template(role: str) -> ValueError:
    return ValueError(f"We couldn't build a roadmap for \"{role}\" yet. Try one of: "
                      f"{', '.join(role_templates.role_names())}.")


_REASONS = (("timeout", "the AI took too long"), ("budget", "the AI took too long"),
            ("http_429", "the AI providers are at their rate limit"), ("cooldown", "the AI providers are at their rate limit"),
            ("busy", "the AI is busy with other requests"), ("goal_budget", "this goal used today's AI calls"),
            ("network", "the AI providers could not be reached"), ("http_5xx", "the AI providers had an error"),
            ("no_provider", "no AI provider key is set"), ("invalid", "the AI's plan was not usable"),
            ("rejected", "the AI's plan was not usable"))


def _planner_failed(role: str, error: str | None) -> ValueError:
    """Live mode, no template: say why the AI could not plan (from the router's short error code)."""
    reason = next((text for code, text in _REASONS if (error or "").startswith(code)), "the AI did not answer")
    return ValueError(f"Our AI planner couldn't design a roadmap for \"{role}\" right now ({reason}). "
                      "Try again in a minute.")


def precheck(goal_text: str, deadline: date | None = None, mode: str | None = None,
             today: date | None = None) -> dict:
    """Fast checks before a build is queued (no LLM): a past deadline, or a role without a template in mock mode
    (where nothing else could build it). Returns the heuristic parse; raises ValueError for the learner."""
    parsed = parse_goal_heuristic(goal_text, deadline, today or date.today())
    if (mode or config.LLM_MODE) != "live" and not parsed["template"] and not role_packs.find(parsed["role"]):
        raise _no_template(parsed["role"])
    return parsed


def run(goal_text: str, weekly_hours: float, deadline: date | None = None, profile: dict | None = None,
        mode: str | None = None, today: date | None = None, progress=None, db=None, search=None) -> AgentResult:
    """AgentResult(data={plan, report, parsed, sources, evidence_kind}, source='template:<name>' | provider, rationale).
    Raises ValueError (shown to the learner) when no roadmap can be built. `progress(stage, message)` (optional) is
    called as the build moves on: reading -> researching -> designing -> checking. `db` caches searches; `search` is
    an optional SearchProvider (tests)."""
    report_progress = progress or (lambda stage, message: None)
    mode = mode or config.LLM_MODE
    today = today or date.today()
    report_progress("reading", "Reading your goal")
    parsed = parse_goal(goal_text, deadline, profile, mode, today)
    weeks = int(parsed.get("horizon_weeks") or DEFAULT_WEEKS)
    template = parsed.get("template")
    learned = None if template else role_packs.find(parsed["role"])
    job_ready = role_templates.role_templates()[template]["job_ready"] if template else True
    report_progress("researching", "Looking at job descriptions and roadmaps for this role")
    found = web.research(parsed["role"], template, mode, db, search)
    if found["kind"] == "none" and learned is not None and (saved := role_packs.sources(learned["name"])):
        found = {"docs": saved, "kind": "sample"}  # the sources this role's pack was designed from
    docs = found["docs"]
    extra = {"sources": [{"url": d["url"], "title": d["title"]} for d in docs], "evidence_kind": found["kind"]}
    report_progress("designing", "Choosing the topics for your roadmap")
    if learned is not None:  # an AI roadmap saved for this role earlier: no LLM call, fitted to this learner
        report_progress("checking", "Checking the plan against your time")
        plan, report = validate_curriculum(skills.attach_evidence(role_packs.plan_of(learned), docs), weeks,
                                           weekly_hours, job_ready)
        role_packs.used(learned["name"])
        parsed["learned"] = learned["name"]
        return AgentResult({"plan": plan, "report": report, "parsed": parsed, **extra}, f"learned:{learned['name']}",
                           plan["rationale"])
    error = None
    if mode == "live":
        try:
            res = synthesize(parsed, goal_text, weekly_hours, profile, market_summary(docs))
            error = router.last_error()
            if res.data:
                report_progress("checking", "Checking the plan against your time")
                plan, report = validate_curriculum(skills.attach_evidence(res.data, docs), weeks, weekly_hours,
                                                   job_ready)
                if not template and (name := role_packs.create(parsed["role"], res.data, res.source, docs)):
                    parsed["learned"], parsed["learned_new"] = name, True  # M10b: pre-warm its questions
                return AgentResult({"plan": plan, "report": report, "parsed": parsed, **extra}, res.source,
                                   plan["rationale"])
        except ValueError as e:  # the validator rejected the proposal: use the template
            log.warning("skill_synthesis proposal rejected: %s", e)
            error = "rejected"
        except Exception:  # never surface raw LLM errors
            log.exception("skill_synthesis crashed")
            error = "crash"
    if not template:
        raise _planner_failed(parsed["role"], error) if mode == "live" else _no_template(parsed["role"])
    report_progress("checking", "Checking the plan against your time")
    plan, report = validate_curriculum(skills.attach_evidence(role_templates.role_plan(template), docs), weeks,
                                       weekly_hours, job_ready)
    return AgentResult({"plan": plan, "report": report, "parsed": parsed, **extra}, f"template:{template}",
                       plan["rationale"])
