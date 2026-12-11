"""Roadmap topic rules (FULL_SPEC section 3, M6): unlocks, diagnostic/gate composition, grading, outcomes. Pure Python.

A topic is a dict {key, kind, priority, prereqs: [key], subtopics: [{key, title}]}. Questions are bank-format dicts
{id, subtopic, question, options, correct_index, explanation, difficulty?} (+ `review: True` and `node_key` for the gate's
spaced-review question). No LLM here; agents only supply question pools.
"""
import random

from app import config

DONE = ("passed", "skipped")
LEARNING = ("open", "partial")
DIAG_SKIP = 0.75          # diagnostic score to skip a topic...
DIAG_SUBTOPIC_FLOOR = 0.4  # ...with no subtopic below this
DIAG_PARTIAL = 0.5        # diagnostic score for a partial skip (only weak subtopics stay)
WEAK_BELOW = 0.75         # a subtopic scoring below this is weak
DIAG_MIN, DIAG_MAX = 6, 8
MIN_POOL = 6              # a usable question pool / pack-bank topic: this many questions covering every subtopic
HARD_STREAK = 3          # this many topics tested out in a row -> the next diagnostic is hard (FULL_SPEC 3)
DIFFICULTIES = ("easy", "medium", "hard")
GATE_SIZE = config.TEST_SIZE
GATE_PASS = config.PASS_OVERALL


# --- unlocks ---

def refresh_unlocks(nodes: list[dict], statuses: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Locked topics whose prerequisites are all passed/skipped become pending_diagnostic (projects: open).
    Returns (new statuses, keys unlocked now). Missing statuses count as locked."""
    out = {n["key"]: statuses.get(n["key"], "locked") for n in nodes}
    unlocked = []
    for n in nodes:
        if out[n["key"]] == "locked" and all(out.get(p) in DONE for p in n.get("prereqs", [])):
            out[n["key"]] = "open" if n.get("kind") == "project" else "pending_diagnostic"
            unlocked.append(n["key"])
    return out, unlocked


def goal_complete(nodes: list[dict], statuses: dict[str, str]) -> bool:
    core = [n for n in nodes if n.get("priority") == "must_have"]
    return bool(core) and all(statuses.get(n["key"]) in DONE for n in core)


# --- composing tests ---

def _with_shuffled_options(q: dict, rng: random.Random) -> dict:
    order = list(range(4))
    rng.shuffle(order)
    return {**q, "options": [q["options"][i] for i in order], "correct_index": order.index(q["correct_index"])}


def difficulty_of(q: dict) -> str:
    """A question's difficulty; untagged questions count as medium."""
    return q.get("difficulty") if q.get("difficulty") in DIFFICULTIES else "medium"


def skip_streak(outcomes: list[str | None]) -> int:
    """How many of the newest diagnostics (newest first) ended `skipped` in a row."""
    n = 0
    for o in outcomes:
        if o != "skipped":
            break
        n += 1
    return n


def hard_mode(outcomes: list[str | None]) -> bool:
    return skip_streak(outcomes) >= HARD_STREAK


def build_diagnostic(pool: list[dict], subtopic_keys: list[str], rng: random.Random | None = None,
                     hard: bool = False) -> list[dict]:
    """6-8 questions taking turns across subtopics, so every subtopic with questions is covered. `hard`: within each
    subtopic hard questions are drawn first (the rest only top up when there are not enough hard ones)."""
    rng = rng or random.Random()
    by_sub = {k: [q for q in pool if q["subtopic"] == k] for k in subtopic_keys}
    for qs in by_sub.values():
        rng.shuffle(qs)
        if hard:  # pop() takes from the end: hard questions go last
            qs.sort(key=lambda q: difficulty_of(q) == "hard")
    want = min(len(pool), max(DIAG_MIN, min(DIAG_MAX, 2 * len(subtopic_keys))))
    picked: list[dict] = []
    while len(picked) < want and any(by_sub.values()):
        for k in subtopic_keys:
            if by_sub[k] and len(picked) < want:
                picked.append(by_sub[k].pop())
    rng.shuffle(picked)
    return [_with_shuffled_options(q, rng) for q in picked]


def build_gate(pool: list[dict], weak: list[str], seen_ids: set[str], rng: random.Random | None = None,
               review: dict | None = None) -> list[dict]:
    """GATE_SIZE questions: unseen before seen, weak subtopics first; plus an optional spaced-review question from an
    earlier topic (marked `review`, not counted)."""
    rng = rng or random.Random()
    shuffled = list(pool)
    rng.shuffle(shuffled)
    shuffled.sort(key=lambda q: (q["id"] in seen_ids, q["subtopic"] not in weak))
    picked = shuffled[:GATE_SIZE]
    if review is not None:
        picked.append({**review, "review": True})
    rng.shuffle(picked)
    return [_with_shuffled_options(q, rng) for q in picked]


def client_view(questions: list[dict], subtopic_titles: dict[str, str]) -> list[dict]:
    """What the learner sees before submitting: no correct_index, no explanation."""
    return [{"id": q["id"], "question": q["question"], "options": q["options"],
             "subtopic": "Review" if q.get("review") else subtopic_titles.get(q["subtopic"], ""),
             "review": bool(q.get("review"))} for q in questions]


# --- grading and outcomes ---

def grade_node(questions: list[dict], responses: dict[str, int]) -> dict:
    """{score, per_subtopic, per_question, review}. The review question is reported but never counted."""
    asked: dict[str, int] = {}
    right: dict[str, int] = {}
    per_question, review = [], None
    for q in questions:
        chosen = responses.get(q["id"])
        ok = chosen == q["correct_index"]
        row = {"question_id": q["id"], "subtopic": q["subtopic"], "chosen": chosen, "correct_index": q["correct_index"],
               "correct": ok, "explanation": q["explanation"], "review": bool(q.get("review"))}
        per_question.append(row)
        if q.get("review"):
            review = {"node_key": q.get("node_key"), "correct": ok}
            continue
        asked[q["subtopic"]] = asked.get(q["subtopic"], 0) + 1
        right[q["subtopic"]] = right.get(q["subtopic"], 0) + int(ok)
    counted = sum(asked.values())
    per_subtopic = {k: right[k] / asked[k] for k in asked}
    score = sum(right.values()) / counted if counted else 0.0
    return {"score": score, "per_subtopic": per_subtopic, "per_question": per_question, "review": review}


def weak_subtopics(per_subtopic: dict[str, float]) -> list[str]:
    return sorted(k for k, s in per_subtopic.items() if s < WEAK_BELOW)


def diagnostic_outcome(score: float, per_subtopic: dict[str, float]) -> tuple[str, list[str]]:
    """skipped (mastered) | partial (only weak subtopics to learn) | open (learn it all)."""
    if score >= DIAG_SKIP and all(s >= DIAG_SUBTOPIC_FLOOR for s in per_subtopic.values()):
        return "skipped", []
    if score >= DIAG_PARTIAL:
        return "partial", weak_subtopics(per_subtopic)
    return "open", weak_subtopics(per_subtopic)


def gate_outcome(score: float, per_subtopic: dict[str, float], current: str) -> tuple[str, list[str]]:
    """passed, or the topic stays as it was (open/partial) with its weak subtopics updated for the retry."""
    if score >= GATE_PASS:
        return "passed", []
    return current, weak_subtopics(per_subtopic)
