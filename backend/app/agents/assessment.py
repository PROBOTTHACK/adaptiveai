"""Assessment Agent (FULL_SPEC 2.5, M6): question pools for roadmap topics. It builds questions; it never grades.

Sources, in order (`pool_for`): a stored generated pool (`node_question_pools`), then the hand-written bank of the
roadmap's role template (`data/node_banks/<template>.json`), else nothing (mock mode says the roadmap needs live mode).

Live pipeline (`generate_pool`, run as a background job): router task `node_questions` writes MCQs tagged by subtopic
(prompt: topic title, summary, subtopics, level; never the learner) -> Python lint -> router task `node_verify`, on a
different provider, answers every question blind in one call -> questions whose blind answer differs from the key are
dropped -> a pool needs >= MIN_POOL questions covering every subtopic. Grading and outcomes live in
`engine/node_assessment.py`.
"""
import json
import logging
import random
import re
from functools import lru_cache
from pathlib import Path

from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import role_packs
from app.agents import AgentResult
from app.engine.node_assessment import DIFFICULTIES, MIN_POOL
from app.llm import router
from app.models import NodeQuestionPool

log = logging.getLogger(__name__)
BANKS_DIR = Path(__file__).resolve().parent.parent / "data" / "node_banks"
STEM_LEN = (10, 400)
OPTION_LEN = (1, 200)
BANNED_OPTIONS = re.compile(r"\b(all|none|both) of the (above|options)\b", re.I)
GEN_SYSTEM = ("You write multiple-choice questions for a tutoring app. Output ONLY valid JSON matching the given shape. "
              "No prose, no markdown fences.")
VERIFY_SYSTEM = ("You are taking a multiple-choice quiz. Answer every question with the index (0-3) of the best "
                 "option. Output ONLY valid JSON matching the given shape.")


class NodeMCQ(BaseModel):
    subtopic: int = Field(ge=1, le=8, strict=True)  # 1-based number in the topic's subtopic list
    question: str = Field(min_length=5, max_length=500)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3, strict=True)
    explanation: str = Field(min_length=1, max_length=600)
    difficulty: Literal["easy", "medium", "hard"] = "medium"


class NodeQuestionSet(BaseModel):
    questions: list[NodeMCQ] = Field(min_length=MIN_POOL, max_length=16)


class BlindAnswers(BaseModel):
    answers: list[int] = Field(min_length=1, max_length=16)


# --- lint (also used by scripts/check_data.py on the banks) ---

def lint_question(q: dict, subtopic_keys: list[str]) -> str | None:
    """Why a bank-format question is unusable, or None. Checks shape only, never correctness."""
    opts = q.get("options")
    if not isinstance(opts, list) or len(opts) != 4 or not all(isinstance(o, str) for o in opts):
        return "needs exactly 4 text options"
    if len({o.strip().lower() for o in opts}) != 4:
        return "options must be distinct"
    if any(not (OPTION_LEN[0] <= len(o.strip()) <= OPTION_LEN[1]) for o in opts):
        return "option length out of bounds"
    if any(BANNED_OPTIONS.search(o) for o in opts):
        return 'no "all/none of the above" options'
    if not isinstance(q.get("correct_index"), int) or not 0 <= q["correct_index"] <= 3:
        return "correct_index must be 0-3"
    if not (STEM_LEN[0] <= len(str(q.get("question", "")).strip()) <= STEM_LEN[1]):
        return "question length out of bounds"
    if not str(q.get("explanation", "")).strip():
        return "explanation missing"
    if q.get("subtopic") not in subtopic_keys:
        return "unknown subtopic"
    if "difficulty" in q and q["difficulty"] not in DIFFICULTIES:
        return "difficulty must be easy, medium or hard"
    return None


def lint(questions: list[dict], subtopic_keys: list[str]) -> list[dict]:
    """Questions that pass `lint_question`, without duplicate stems."""
    seen, out = set(), []
    for q in questions:
        stem = re.sub(r"\W+", " ", str(q.get("question", "")).lower()).strip()
        if lint_question(q, subtopic_keys) is None and stem not in seen:
            seen.add(stem)
            out.append(q)
    return out


# --- banks and stored pools ---

@lru_cache
def _bank(template: str) -> dict:
    path = BANKS_DIR / f"{template}.json"
    return json.loads(path.read_text(encoding="utf-8"))["nodes"] if path.exists() else {}


def bank_templates() -> list[str]:
    return sorted(p.stem for p in BANKS_DIR.glob("*.json"))


def bank_for(template: str | None, node_key: str) -> list[dict]:
    """Hand-written bank (`data/node_banks/<template>.json`) or, for `learned:<name>`, the role pack's bank."""
    if not template:
        return []
    if (pack := role_packs.name_of(template)) is not None:
        return role_packs.ready_questions(pack, node_key)  # M10b: only topics with a full set
    return list(_bank(template).get(node_key, []))


def scope_for(goal, curriculum) -> str:
    """Pools of template-sourced roadmaps (hand-written `template:` or AI-designed and saved `learned:`) are shared by
    everyone on that template; others belong to one curriculum. The learner whose build created a role pack shares its
    scope too (goal cluster `learned:<name>`, M10b), so their questions fill the pack instead of being made twice."""
    if curriculum.source.startswith(("template:", "learned:")):
        return curriculum.source
    cluster = getattr(goal, "cluster_id", None) or ""
    return cluster if cluster.startswith("learned:") else f"cur:{curriculum.id}"


def pool_for(db: Session, scope: str, template: str | None, node_key: str, level: str) -> tuple[list[dict], str]:
    """(questions, source) for a topic: stored pool -> template bank -> ([], 'none')."""
    stored = db.get(NodeQuestionPool, (scope, node_key, level))
    if stored is not None:
        return list(stored.questions), stored.served_by
    bank = bank_for(template, node_key)
    return (bank, f"bank:{template}") if bank else ([], "none")


# --- live generation + verification ---

def _prompt(node: dict, level: str) -> str:
    subs = "\n".join(f"{i}. {s['title']}" for i, s in enumerate(node["subtopics"], 1))
    return (f"Topic: {node['title']}\nSummary: {node.get('summary', '')[:300]}\nLevel: {level}\nSubtopics:\n{subs}\n"
            f"Write 12 different questions that test understanding (not trivia), covering every subtopic at least "
            "once. Tag each `difficulty` easy, medium or hard; at least 5 are hard (multi-step reasoning, edge cases, "
            "debugging or choosing between close alternatives). Each has exactly 4 distinct options, one correct, no 'all/none of the above', and a one-sentence "
            "explanation. `subtopic` is the subtopic's number.\n"
            'Shape: {"questions": [{"subtopic": int, "question": str, "options": [str, str, str, str], '
            '"correct_index": 0-3, "explanation": str, "difficulty": "easy|medium|hard"}]}')


def generate_pool(node: dict, level: str, rng: random.Random | None = None) -> AgentResult:
    """AgentResult(data=[bank-format questions] | None, source=generator provider, rationale). Live mode only."""
    rng = rng or random.Random()
    keys = [s["key"] for s in node["subtopics"]]
    gen = router.generate("node_questions", router.messages(GEN_SYSTEM, _prompt(node, level)), NodeQuestionSet,
                          mode="live", agent="assessment")
    if not gen.data:
        return AgentResult(None, gen.source, "no provider wrote valid questions")
    raw = [{"id": f"{node['key']}_g{i}", "subtopic": keys[q["subtopic"] - 1] if q["subtopic"] <= len(keys) else None,
            "question": q["question"], "options": q["options"], "correct_index": q["correct_index"],
            "explanation": q["explanation"], "difficulty": q.get("difficulty", "medium")}
           for i, q in enumerate(gen.data["questions"], 1)]
    linted = lint(raw, keys)
    if not linted:
        return AgentResult(None, gen.source, "every generated question failed the lint")
    blind = "\n\n".join(f"Q{i}. {q['question']}\n" + "\n".join(f"  {j}) {o}" for j, o in enumerate(q["options"]))
                        for i, q in enumerate(linted, 1))
    ver = router.generate("node_verify", router.messages(
        VERIFY_SYSTEM, f"{blind}\n\nShape: {{\"answers\": [int, ...]}} (one index per question, in order)"),
        BlindAnswers, mode="live", agent="assessment", generator=gen.source)
    answers = (ver.data or {}).get("answers") or []
    if len(answers) != len(linted):
        return AgentResult(None, gen.source, "verification failed, so no question can be trusted")
    kept = [q for q, a in zip(linted, answers) if a == q["correct_index"]]
    for q in kept:  # the key's position carries no hint
        order = list(range(4))
        rng.shuffle(order)
        q["options"], q["correct_index"] = [q["options"][i] for i in order], order.index(q["correct_index"])
    if len(kept) < MIN_POOL or {q["subtopic"] for q in kept} != set(keys):
        return AgentResult(None, gen.source, f"only {len(kept)} of {len(raw)} questions survived lint + verification")
    return AgentResult(kept, gen.source, f"{len(kept)} of {len(raw)} questions verified by {ver.source}")


def warm_pool(db: Session, scope: str, node: dict, level: str) -> str:
    """Make sure a generated pool exists (live mode). 'cached' | provider | 'failed'. Commits."""
    if db.get(NodeQuestionPool, (scope, node["key"], level)) is not None:
        return "cached"
    res = generate_pool(node, level)
    if res.data is None:
        log.warning("node pool for %s not built: %s", node["key"], res.rationale)
        db.commit()  # keep the agent_runs rows
        return "failed"
    verified_by = res.rationale.rsplit(" ", 1)[-1][:40]
    db.add(NodeQuestionPool(scope=scope[:60], node_key=node["key"], level=level, questions=res.data,
                            served_by=res.source[:40], verified_by=verified_by))
    try:
        db.commit()
    except IntegrityError:  # another job stored it first
        db.rollback()
        return "cached"
    if (pack := role_packs.name_of(scope)) is not None:  # verified questions join the role's pack
        role_packs.add_questions(pack, node["key"], res.data)
    return res.source
