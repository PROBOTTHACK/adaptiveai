"""Branch/merge state machine (SPEC section 3). Scenario: React goal with all js_* + html skipped by diagnostic."""
import random

import pytest
from sqlalchemy import select

from app.engine.branching import apply_result, create_branch, submit_attempt
from app.engine.grader import GradeResult
from app.engine.test_builder import start_attempt
from app.models import Branch, Certificate, Mastery, PathItem
from tests.conftest import JS_AND_HTML, answers_for, branch_items, main_item, make_goal, take


def _mastered(db, goal, concept_id):
    return db.scalar(select(Mastery.mastered).where(Mastery.goal_id == goal.id, Mastery.concept_id == concept_id))


def _to_data_fetching(db):
    goal = make_goal(db, known=JS_AND_HTML)
    for cid in ("react_basics", "react_hooks"):
        assert take(db, main_item(db, goal, cid))["outcome"] == "advance"
    return goal, main_item(db, goal, "react_data_fetching")


def test_fail_on_skipped_prereq_creates_branch_and_pauses_parent(db):
    goal, parent = _to_data_fetching(db)
    res = take(db, parent, wrong={"js_fetch"})
    assert not res["passed"] and res["outcome"] == "branch_created"
    assert parent.status == "paused"
    branch = db.get(Branch, res["branch_id"])
    assert (branch.parent_item_id, branch.depth, branch.status) == (parent.id, 1, "active")
    items = branch_items(db, branch.id)
    assert [(i.concept_id, i.kind, i.status, i.depth) for i in items] == [("js_fetch", "branch", "available", 1)]
    m = db.scalar(select(Mastery).where(Mastery.goal_id == goal.id, Mastery.concept_id == "js_fetch"))
    assert m.mastered is False


def test_passing_branch_merges_back_to_same_parent(db):
    _, parent = _to_data_fetching(db)
    res = take(db, parent, wrong={"js_fetch"})
    [mini] = branch_items(db, res["branch_id"])
    merged = take(db, mini)
    assert merged["outcome"] == "merged"
    assert db.get(Branch, res["branch_id"]).status == "resolved"
    assert parent.status == "in_progress"
    # retake the SAME parent: js_fetch now has a passed item, so it can no longer branch
    again = take(db, parent, wrong={"js_fetch"}, seed=1)
    assert again["outcome"] == "retry" and parent.status == "in_progress"
    assert take(db, parent, seed=2)["outcome"] == "goal_completed"


def test_passed_prerequisite_never_branches(db):
    _, parent = _to_data_fetching(db)  # react_hooks was passed on the main path
    res = take(db, parent, wrong={"react_hooks"})
    assert res["outcome"] == "retry" and parent.status == "in_progress"
    assert db.scalars(select(Branch)).first() is None


def test_depth_cap_two(db):
    _, parent = _to_data_fetching(db)
    b1 = take(db, parent, wrong={"js_fetch"})
    [mini1] = branch_items(db, b1["branch_id"])
    b2 = take(db, mini1, wrong={"js_async"})  # js_async skipped by diagnostic -> depth-2 branch
    assert b2["outcome"] == "branch_created" and mini1.status == "paused"
    [mini2] = branch_items(db, b2["branch_id"])
    assert (mini2.concept_id, mini2.depth) == ("js_async", 2)
    b3 = take(db, mini2, wrong={"js_functions"})  # depth 2 never spawns
    assert b3["outcome"] == "retry" and mini2.status == "in_progress"
    # resolving depth 2 resumes the depth-1 item, not the main item
    assert take(db, mini2, seed=1)["outcome"] == "merged"
    assert mini1.status == "in_progress" and parent.status == "paused"


def test_stale_attempt_rejected_without_state_change(db):
    _, parent = _to_data_fetching(db)
    stale = start_attempt(db, parent, random.Random(1))
    fresh = start_attempt(db, parent, random.Random(2))
    assert submit_attempt(db, fresh, answers_for(fresh, wrong={"js_fetch"}))["outcome"] == "branch_created"
    snapshot = [(i.id, i.status) for i in db.scalars(select(PathItem).order_by(PathItem.id))]
    with pytest.raises(ValueError, match="stale"):
        submit_attempt(db, stale, answers_for(stale))  # all-correct would otherwise pass the paused parent
    assert stale.responses is None and stale.passed is None
    assert [(i.id, i.status) for i in db.scalars(select(PathItem).order_by(PathItem.id))] == snapshot
    assert len(db.scalars(select(Branch)).all()) == 1 and parent.status == "paused"


def test_pass_with_two_thirds_own_masters_own_concept(db):
    # javascript goal, nothing known: js_functions test = 3 own + 1 js_basics (its only prereq)
    goal = make_goal(db, cluster="javascript")
    take(db, main_item(db, goal, "js_basics"))
    item = main_item(db, goal, "js_functions")
    attempt = start_attempt(db, item, random.Random(0))
    answers = answers_for(attempt)
    first_own = next(q for q in attempt.questions if q["concept_id"] == "js_functions")
    answers[first_own["id"]] = (first_own["correct_index"] + 1) % 4
    res = submit_attempt(db, attempt, answers)
    assert res["passed"] and res["concept_scores"]["js_functions"] == pytest.approx(2 / 3)
    assert _mastered(db, goal, "js_functions") is True


def test_pass_does_not_master_prereq_below_threshold(db):
    # A real pass can't contain a wrong prereq (1 question -> 0.0 < 0.5 fails), so drive apply_result directly
    # with a passing result whose prereq scored 0.5: own concept mastered, prereq stays un-mastered.
    goal = make_goal(db, cluster="javascript")
    item = main_item(db, goal, "js_functions")
    item.status = "in_progress"
    apply_result(db, item, GradeResult(0.75, {"js_functions": 2 / 3, "js_basics": 0.5}, True))
    assert _mastered(db, goal, "js_functions") is True
    assert _mastered(db, goal, "js_basics") is False


def test_branch_max_three_items_and_lane_unlock(db):
    goal, parent = _to_data_fetching(db)
    branch = create_branch(db, parent, ["js_basics", "js_functions", "js_async", "js_fetch"])
    items = branch_items(db, branch.id)
    assert [i.concept_id for i in items] == ["js_basics", "js_functions", "js_async"]
    assert [i.status for i in items] == ["available", "locked", "locked"]
    assert take(db, items[0])["outcome"] == "advance"
    assert [i.status for i in items] == ["passed", "available", "locked"]
    assert parent.status == "paused"


def test_goal_cluster_certified_when_mastered(db):
    goal = make_goal(db, known=JS_AND_HTML)
    assert take(db, main_item(db, goal, "react_basics"))["new_certificates"] == []
    assert take(db, main_item(db, goal, "react_hooks"))["new_certificates"] == []
    last = take(db, main_item(db, goal, "react_data_fetching"))
    assert last["outcome"] == "goal_completed"
    assert [c.cluster_id for c in last["new_certificates"]] == ["react"]
    assert db.scalars(select(Certificate)).all() == last["new_certificates"]


def test_unrelated_cluster_not_certified(db):
    # javascript is fully mastered via the diagnostic, but it is a prerequisite cluster of the react goal
    goal = make_goal(db, known=JS_AND_HTML)
    take(db, main_item(db, goal, "react_basics"))
    take(db, main_item(db, goal, "react_hooks"))
    take(db, main_item(db, goal, "react_data_fetching"))
    clusters = {c.cluster_id for c in db.scalars(select(Certificate))}
    assert "javascript" not in clusters and "frontend" not in clusters


def test_diagnostic_alone_issues_no_certificate(db):
    goal = make_goal(db, cluster="frontend", known={"html_basics", "css_basics"})
    assert goal.status == "completed"
    assert db.scalars(select(Certificate)).first() is None


def test_certificate_issued_once_per_user(db):
    goal = make_goal(db, cluster="frontend", known={"html_basics"})
    assert [c.cluster_id for c in take(db, main_item(db, goal, "css_basics"))["new_certificates"]] == ["frontend"]
    again = make_goal(db, cluster="frontend", seed=1)
    take(db, main_item(db, again, "html_basics"))
    assert take(db, main_item(db, again, "css_basics"))["new_certificates"] == []
