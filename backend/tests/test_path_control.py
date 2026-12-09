"""M8a: pure Path Controller rules (engine/path_control.py)."""
import random

import pytest

from app.engine import path_control as rules
from app.llm import router

TOPIC = {"key": "js_fetch", "title": "Fetch API",
         "subtopics": [{"key": "s0", "title": "Requests"}, {"key": "s1", "title": "Responses"},
                       {"key": "s2", "title": "Errors"}]}
TITLES = {"js_async": "Promises & async/await", "js_fetch": "Fetch API"}


def gaps(score=0.4, per=None, review=None, prereqs=("js_async",), earlier=()):
    return rules.detect_gaps(score, per or {"s0": 1.0, "s1": 0.0, "s2": 0.5}, review, list(prereqs), list(earlier))


def test_gap_detection():
    g = gaps(review={"node_key": "js_async", "correct": False}, earlier=[["s1"], ["s2"]])
    assert g["weak_subtopics"] == ["s1"] and g["weak_prereqs"] == ["js_async"]
    assert g["repeated"] == ["s1"] and g["repeat_failure"] and not g["near_miss"]
    assert gaps(review={"node_key": "html_basics", "correct": False})["weak_prereqs"] == []  # not a direct prereq
    assert gaps(review={"node_key": "js_async", "correct": True})["weak_prereqs"] == []
    assert gaps(0.65, {"s0": 0.5, "s1": 1.0})["near_miss"]


@pytest.mark.parametrize("passed,kw,action", [
    (True, {"review": {"node_key": "js_async", "correct": False}}, "advance"),
    (False, {"review": {"node_key": "js_async", "correct": False}}, "branch_prereq"),
    (False, {"earlier": [["s1"]]}, "branch_micro"),
    (False, {"score": 0.65, "per": {"s0": 0.5, "s1": 1.0}}, "retry"),
    (False, {}, "retry_with_focus"),
])
def test_decision_table(passed, kw, action):
    assert rules.choose_action(passed, gaps(**kw)) == action


def test_heuristic_items():
    g = gaps(review={"node_key": "js_async", "correct": False}, earlier=[["s1"]])
    [prereq] = rules.heuristic_items("branch_prereq", g, TOPIC, TITLES)
    assert (prereq["ref"], prereq["kind"], prereq["title"]) == ("node:js_async", "prereq", "Promises & async/await")
    [micro] = rules.heuristic_items("branch_micro", g, TOPIC, TITLES)
    assert (micro["ref"], micro["subtopic_key"], micro["title"]) == ("sub:js_fetch:s1", "s1", "Responses")
    assert rules.heuristic_items("retry", g, TOPIC, TITLES) == []


CANDS = rules.candidates(TOPIC, ["js_async"], TITLES, ["s1"])
GOOD = router.load_fixture("root_cause")


def test_valid_root_causes_follow_branch_order():
    items = rules.validate_root_causes(GOOD, CANDS)
    assert [i["ref"] for i in items] == ["new:event_loop_basics", "node:js_async"]
    assert items[0] | {"why": ""} == {"ref": "new:event_loop_basics", "kind": "new", "title": "Event loop basics",
                                     "node_key": "new_event_loop_basics", "subtopic_key": "s0", "why": ""}
    assert items[1]["kind"] == "prereq" and items[1]["why"].startswith("Promise chaining")


def cause(ref, title=None):
    return {"ref": ref, "title": title, "why": "because"}


@pytest.mark.parametrize("output,why", [
    ({"root_causes": [cause("node:quantum")]}, "unknown ref"),
    ({"root_causes": []}, "1-3"),
    ({"root_causes": [cause(f"new:c{i}", "C") for i in range(4)]}, "1-3"),
    ({"root_causes": [cause(f"new:c{i}", "C") for i in range(3)]}, "at most 2 new"),
    ({"root_causes": [cause("new:x")]}, "title"),
    ({"root_causes": [cause("new:x", "T" * 61)]}, "title"),
    ({"root_causes": [cause("node:js_async"), cause("node:js_async")]}, "duplicate"),
    ({"root_causes": [cause("node:js_async")], "branch_order": ["sub:js_fetch:s1"]}, "branch_order"),
])
def test_bad_root_causes_are_rejected(output, why):
    with pytest.raises(ValueError, match=why):
        rules.validate_root_causes(output, CANDS)


def test_candidates_only_list_prereqs_and_weak_subtopics():
    assert sorted(CANDS) == ["node:js_async", "sub:js_fetch:s1"]


def test_branch_test_prefers_the_subtopic_and_unseen_questions():
    pool = [{"id": f"q{i}", "subtopic": "s1" if i < 3 else "s0", "question": f"Q{i}?",
             "options": ["a", "b", "c", "d"], "correct_index": 0, "explanation": "e"} for i in range(8)]
    qs = rules.build_branch_test(pool, "s1", {"q0"}, random.Random(1))
    assert len(qs) == 4 and [q["subtopic"] for q in qs].count("s1") == 3
    assert "q0" in {q["id"] for q in qs}  # seen questions only fill up after unseen ones of the subtopic
    assert len(rules.build_branch_test(pool[:3], None, set(), random.Random(1))) == 3


def test_item_lesson_and_merge():
    lesson = rules.item_lesson({"ref": "node:js_async", "title": "Promises", "subtopic_key": None}, "Fetch API")
    assert lesson["kind"] == "review" and lesson["est_minutes"] <= 20 and len(lesson["objectives"]) == 3
    assert lesson["key"] == "fix_node_js_async"
    assert rules.merge_ready(["passed", "pruned"]) and not rules.merge_ready(["passed", "open"])
    assert not rules.merge_ready([])
