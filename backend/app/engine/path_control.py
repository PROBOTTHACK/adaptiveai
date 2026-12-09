"""Path Controller rules for roadmap topics (FULL_SPEC section 6, M8a). Pure Python, no LLM, no DB.

After a failed topic test: detect gaps -> choose an action (decision table) -> remedial items (heuristic, or an AI
root-cause proposal that `validate_root_causes` accepts). Items are refs:
  node:<key>        an earlier topic (a weak prerequisite, or a skipped topic under review)
  sub:<node>:<s>    one subtopic of a topic
  new:<slug>        a micro-concept proposed by the AI (live mode only)
"""
import random
import re

from app import config
from app.engine.node_assessment import _with_shuffled_options

ACTIONS = ("advance", "retry", "retry_with_focus", "branch_prereq", "branch_micro")
DONE = ("passed", "pruned")


def node_ref(key: str) -> str:
    return f"node:{key}"


def sub_ref(node_key: str, sub_key: str) -> str:
    return f"sub:{node_key}:{sub_key}"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:50]


def detect_gaps(score: float, per_subtopic: dict[str, float], review: dict | None, prereqs: list[str],
                earlier_weak: list[list[str]]) -> dict:
    """§6.2. `review` = the gate's uncounted review question {node_key, correct}; `earlier_weak` = weak subtopics of
    this topic's earlier failed topic tests."""
    weak = sorted(k for k, s in per_subtopic.items() if s < config.REMEDIAL_WEAK_BELOW)
    weak_prereqs = [review["node_key"]] if review and not review["correct"] and review.get("node_key") in prereqs \
        else []
    repeated = sorted({k for k in weak if any(k in w for w in earlier_weak)})
    return {"weak_subtopics": weak, "weak_prereqs": weak_prereqs, "repeated": repeated,
            "repeat_failure": bool(repeated), "near_miss": score >= config.NEAR_MISS and not weak}


def choose_action(passed: bool, gaps: dict) -> str:
    """§6.3 decision table. Remedial items never branch again (depth 1)."""
    if passed:
        return "advance"
    if gaps["weak_prereqs"]:
        return "branch_prereq"
    if gaps["repeat_failure"]:
        return "branch_micro"
    if gaps["near_miss"]:
        return "retry"
    return "retry_with_focus"


def heuristic_items(action: str, gaps: dict, topic: dict, titles: dict[str, str]) -> list[dict]:
    """Items for a branch action without the AI: the weak prerequisite, or the repeatedly weak subtopics."""
    subs = {s["key"]: s["title"] for s in topic["subtopics"]}
    if action == "branch_prereq":
        return [{"ref": node_ref(k), "kind": "prereq", "title": titles.get(k, k), "node_key": k, "subtopic_key": None,
                 "why": "You missed the review question on this earlier topic."} for k in gaps["weak_prereqs"]]
    if action == "branch_micro":
        return [{"ref": sub_ref(topic["key"], k), "kind": "subtopic", "title": subs.get(k, k), "node_key": topic["key"],
                 "subtopic_key": k, "why": "Weak in two topic tests in a row."}
                for k in gaps["repeated"][: config.MAX_BRANCH_ITEMS]]
    return []


def candidates(topic: dict, prereqs: list[str], titles: dict[str, str], weak: list[str]) -> dict[str, dict]:
    """Refs the AI may choose: direct prerequisites and this topic's weak subtopics."""
    out = {node_ref(k): {"ref": node_ref(k), "kind": "prereq", "title": titles.get(k, k), "node_key": k,
                         "subtopic_key": None} for k in prereqs}
    subs = {s["key"]: s["title"] for s in topic["subtopics"]}
    for k in weak:
        out[sub_ref(topic["key"], k)] = {"ref": sub_ref(topic["key"], k), "kind": "subtopic", "title": subs.get(k, k),
                                         "node_key": topic["key"], "subtopic_key": k}
    return out


def validate_root_causes(output: dict, cands: dict[str, dict]) -> list[dict]:
    """§6.4 validation of an AI proposal -> items in branch order. Raises ValueError when unusable."""
    causes = output.get("root_causes") or []
    if not causes or len(causes) > config.MAX_BRANCH_ITEMS:
        raise ValueError(f"need 1-{config.MAX_BRANCH_ITEMS} root causes")
    items: dict[str, dict] = {}
    for c in causes:
        ref, why = str(c.get("ref", "")), str(c.get("why", "")).strip()[:400]
        if ref in items:
            raise ValueError(f"duplicate ref {ref}")
        if ref in cands:
            items[ref] = {**cands[ref], "why": why}
        elif ref.startswith("new:"):
            title = str(c.get("title") or "").strip()
            key = slug(ref[4:])
            if not key or not title or len(title) > 60:
                raise ValueError(f"{ref}: a new concept needs a slug and a title of at most 60 characters")
            items[ref] = {"ref": f"new:{key}", "kind": "new", "title": title, "node_key": f"new_{key}",
                          "subtopic_key": "s0", "why": why}
        else:
            raise ValueError(f"unknown ref {ref!r}")
    if sum(1 for i in items.values() if i["kind"] == "new") > config.BRANCH_MAX_NEW:
        raise ValueError(f"at most {config.BRANCH_MAX_NEW} new concepts")
    order = [str(r) for r in output.get("branch_order") or list(items)]
    if sorted(order) != sorted(items):
        raise ValueError("branch_order must list every root cause once")
    return [items[r] for r in order]


def item_lesson(item: dict, topic_title: str) -> dict:
    """A syllabus-shaped mini-lesson entry for the Content Agent (<= BRANCH_LESSON_MINUTES)."""
    t = item["title"]
    return {"key": f"fix_{slug(item['ref'])}"[:60], "title": f"Refresher: {t}"[:120], "subtopic": item["subtopic_key"],
            "objectives": [f"Explain {t} in your own words", f"Fix the mistakes you made with {t}",
                           f"Use {t} again in {topic_title}"],
            "est_minutes": config.BRANCH_LESSON_MINUTES, "kind": "review", "day_index": 1,
            "search_queries": [f"{t} explained"[:120], f"{t} common mistakes"[:120]]}


def build_branch_test(pool: list[dict], subtopic: str | None, seen: set[str], rng: random.Random | None = None,
                      n: int | None = None) -> list[dict]:
    """BRANCH_TEST_SIZE questions: the item's subtopic first (when it has one), unseen before seen."""
    rng = rng or random.Random()
    n = n or config.BRANCH_TEST_SIZE
    shuffled = list(pool)
    rng.shuffle(shuffled)
    shuffled.sort(key=lambda q: (subtopic is not None and q["subtopic"] != subtopic, q["id"] in seen))
    return [_with_shuffled_options(q, rng) for q in shuffled[:n]]


def merge_ready(item_statuses: list[str]) -> bool:
    return bool(item_statuses) and all(s in DONE for s in item_statuses)
