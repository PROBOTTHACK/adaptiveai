"""M6: pure topic rules (engine/node_assessment.py)."""
import random

import pytest

from app.engine import node_assessment as rules

SUBS = ["s0", "s1", "s2"]


def q(i, sub, correct=0):
    return {"id": f"q{i}", "subtopic": sub, "question": f"Question {i}?", "options": [f"a{i}", f"b{i}", f"c{i}", f"d{i}"],
            "correct_index": correct, "explanation": "because"}


POOL = [q(i, SUBS[i % 3]) for i in range(10)]
TOPICS = [{"key": "a", "kind": "topic", "priority": "must_have", "prereqs": []},
          {"key": "b", "kind": "topic", "priority": "must_have", "prereqs": ["a"]},
          {"key": "c", "kind": "topic", "priority": "nice_to_have", "prereqs": ["a"]},
          {"key": "d", "kind": "topic", "priority": "must_have", "prereqs": ["b", "c"]},
          {"key": "cap", "kind": "project", "priority": "must_have", "prereqs": ["d"]}]


def answers(questions, wrong=lambda q: False):
    return {x["id"]: (x["correct_index"] + 1) % 4 if wrong(x) else x["correct_index"] for x in questions}


# --- unlocks and completion ---

def test_unlocks_follow_prerequisites_and_projects_open_directly():
    s, unlocked = rules.refresh_unlocks(TOPICS, {})
    assert (s, unlocked) == ({"a": "pending_diagnostic", "b": "locked", "c": "locked", "d": "locked",
                              "cap": "locked"}, ["a"])
    s, unlocked = rules.refresh_unlocks(TOPICS, {**s, "a": "skipped"})
    assert unlocked == ["b", "c"]
    s, unlocked = rules.refresh_unlocks(TOPICS, {**s, "b": "passed", "c": "open"})
    assert unlocked == [] and s["d"] == "locked"  # c is still being learned
    s, unlocked = rules.refresh_unlocks(TOPICS, {**s, "c": "passed"})
    assert unlocked == ["d"]
    s, unlocked = rules.refresh_unlocks(TOPICS, {**s, "d": "passed"})
    assert unlocked == ["cap"] and s["cap"] == "open"


def test_goal_complete_needs_every_core_topic_only():
    done = {"a": "passed", "b": "skipped", "d": "passed", "cap": "passed", "c": "locked"}
    assert rules.goal_complete(TOPICS, done)
    assert not rules.goal_complete(TOPICS, {**done, "cap": "open"})
    assert not rules.goal_complete([], {})


# --- composition ---

@pytest.mark.parametrize("seed", range(20))
def test_diagnostic_covers_every_subtopic_and_hides_the_key_position(seed):
    qs = rules.build_diagnostic(POOL, SUBS, random.Random(seed))
    assert rules.DIAG_MIN <= len(qs) <= rules.DIAG_MAX and {x["subtopic"] for x in qs} == set(SUBS)
    assert len({x["id"] for x in qs}) == len(qs)
    for x in qs:  # options shuffled, key follows its option
        assert x["options"][x["correct_index"]] == f"a{x['id'][1:]}"


def test_diagnostic_with_a_small_pool_uses_what_exists():
    assert len(rules.build_diagnostic(POOL[:4], SUBS, random.Random(1))) == 4


def test_gate_prefers_unseen_then_weak_and_adds_an_uncounted_review():
    seen = {"q0", "q1", "q2", "q3", "q4"}
    review = {**q(99, "s0"), "id": "review:q99", "node_key": "older"}
    qs = rules.build_gate(POOL, ["s1"], seen, random.Random(3), review)
    own = [x for x in qs if not x.get("review")]
    assert len(own) == rules.GATE_SIZE and not {x["id"] for x in own} & seen
    assert {x["id"] for x in own} == {"q5", "q6", "q7", "q8", "q9"}  # unseen beats weak
    fresh = [x for x in rules.build_gate(POOL, ["s1"], set(), random.Random(3))]
    assert {x["id"] for x in fresh} >= {"q1", "q4", "q7"}  # among unseen, every weak-subtopic question first
    assert [x["id"] for x in qs if x.get("review")] == ["review:q99"]
    graded = rules.grade_node(qs, answers(qs, wrong=lambda x: x.get("review")))
    assert graded["score"] == 1.0 and graded["review"] == {"node_key": "older", "correct": False}


def test_gate_reuses_seen_questions_when_the_pool_runs_out():
    qs = rules.build_gate(POOL[:6], [], {x["id"] for x in POOL[:6]}, random.Random(0))
    assert len(qs) == rules.GATE_SIZE


def test_client_view_has_no_answers():
    view = rules.client_view(rules.build_diagnostic(POOL, SUBS), {"s0": "Zero"})
    assert all(set(v) == {"id", "question", "options", "subtopic", "review"} for v in view)


# --- outcomes ---

def per(scores):
    return dict(zip(SUBS, scores))


@pytest.mark.parametrize("score,subs,expected", [
    (1.0, (1, 1, 1), ("skipped", [])),
    (0.75, (1, 0.5, 0.75), ("skipped", [])),          # 0.75 is a skip; 0.5 is above the floor
    (0.8, (1, 1, 0.33), ("partial", ["s2"])),          # a subtopic below 0.4 vetoes the skip
    (0.74, (1, 0.5, 0.75), ("partial", ["s1"])),
    (0.5, (0.5, 0.5, 0.5), ("partial", ["s0", "s1", "s2"])),
    (0.49, (1, 0, 0.5), ("open", ["s1", "s2"])),
    (0.0, (0, 0, 0), ("open", ["s0", "s1", "s2"])),
])
def test_diagnostic_outcomes(score, subs, expected):
    assert rules.diagnostic_outcome(score, per(subs)) == expected


def test_gate_outcome_passes_at_the_threshold_and_keeps_status_otherwise():
    assert rules.gate_outcome(rules.GATE_PASS, per((1, 0.5, 0.5)), "open") == ("passed", [])
    assert rules.gate_outcome(0.6, per((1, 0.5, 0.5)), "partial") == ("partial", ["s1", "s2"])


def test_grading_counts_missing_answers_as_wrong():
    qs = POOL[:4]
    graded = rules.grade_node(qs, {"q0": 0, "q1": 0})
    assert graded["score"] == 0.5 and graded["per_subtopic"] == {"s0": 0.5, "s1": 1.0, "s2": 0.0}


# --- M10a: anti-gaming hard pool ---

def test_skip_streak_counts_newest_skips_in_a_row():
    assert rules.skip_streak([]) == 0
    assert rules.skip_streak(["skipped", "skipped", "partial", "skipped"]) == 2
    assert rules.hard_mode(["skipped"] * 3) and rules.hard_mode(["skipped"] * 4 + ["open"])
    assert not rules.hard_mode(["skipped", "skipped", "open", "skipped"])


def test_difficulty_defaults_to_medium():
    assert rules.difficulty_of({}) == "medium" and rules.difficulty_of({"difficulty": "weird"}) == "medium"
    assert rules.difficulty_of({"difficulty": "hard"}) == "hard"


@pytest.mark.parametrize("seed", range(5))
def test_hard_diagnostic_draws_hard_questions_first_and_still_covers_subtopics(seed):
    pool = [{**x, "difficulty": "hard"} if i in (0, 1, 2, 3) else x for i, x in enumerate(POOL)]
    hard_ids = {"q0", "q1", "q2", "q3"}
    picked = rules.build_diagnostic(pool, SUBS, random.Random(seed), hard=True)
    assert hard_ids <= {x["id"] for x in picked} and {x["subtopic"] for x in picked} == set(SUBS)
    assert len(picked) == 6  # topped up with the rest
    only_hard = [{**x, "difficulty": "hard"} for x in POOL]
    assert len(rules.build_diagnostic(only_hard, SUBS, random.Random(seed), hard=True)) == 6
