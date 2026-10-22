"""L5 engine hooks: proposed paths, reviewer-picked branches and pluggable question pools (all validated, no LLM)."""
import random

from sqlalchemy import select

from app.engine import graph
from app.engine.path_builder import validate_plan
from app.engine.test_builder import build_test
from app.models import Certificate, Goal, PathItem
from conftest import JS_AND_HTML, branch_items, main_item, make_goal, take

MERN = graph.target_concepts("mern")


def plan_of(db, goal):
    return [i.concept_id for i in db.scalars(select(PathItem).where(PathItem.goal_id == goal.id, PathItem.kind == "main")
                                             .order_by(PathItem.position))]


def assert_prereqs_first(path):
    for i, c in enumerate(path):
        assert graph.ancestors(c) & set(path) <= set(path[:i]), c


def test_validate_plan_filters_forces_cluster_concepts_and_orders():
    proposed = ["mern_integration", "bogus", "node_basics", "node_basics", "html_basics", 42, "mongodb_basics"]
    plan = validate_plan(proposed, "mern", mastered={"html_basics"})
    assert "bogus" not in plan and "html_basics" not in plan and len(plan) == len(set(plan))
    assert set(plan) == {"node_basics", "mongodb_basics", "mern_integration"}  # cluster concept forced in, others skipped
    assert plan[-1] == "mern_integration"  # moved after its prerequisites
    assert_prereqs_first(plan)


def test_validate_plan_keeps_order_through_skipped_prereqs():
    # js_functions is skipped, but react_basics still has to come after js_basics (a transitive prerequisite)
    plan = validate_plan(["react_basics", "js_basics", "react_hooks", "react_data_fetching"], "react", set())
    assert plan.index("js_basics") < plan.index("react_basics")
    assert "js_functions" not in plan


def test_validate_plan_keeps_preferred_order_when_valid():
    pref = ["js_basics", "html_basics", "js_functions", "js_async", "react_basics"]  # standard order starts with html
    assert validate_plan(pref, "react", set())[:5] == pref


def test_proposed_path_is_used_after_validation_and_recorded(db):
    seen = {}

    def proposer(cluster, profile, confidences, candidates):
        seen.update(cluster=cluster, candidates=candidates, confidences=confidences)
        return ["react_data_fetching", "js_fetch", "unknown", "react_basics"], "You know JS well.", "groq"

    goal = make_goal(db, "react", known=("js_basics", "js_functions", "html_basics"), proposer=proposer)
    path = plan_of(db, goal)
    assert seen["cluster"] == "react" and "js_basics" not in seen["candidates"]
    assert seen["confidences"]["js_basics"] == 1.0 and seen["confidences"]["js_async"] == 0.0
    assert set(path) == {"js_fetch", "react_basics", "react_hooks", "react_data_fetching"}  # js_async skipped by plan
    assert_prereqs_first(path)
    assert (goal.plan_source, goal.plan_rationale) == ("groq", "You know JS well.")
    assert db.scalar(select(PathItem).where(PathItem.goal_id == goal.id, PathItem.position == 0)).status == "available"


def test_no_or_empty_proposal_keeps_standard_path(db):
    standard = plan_of(db, make_goal(db, "react", seed=1))
    for proposer in (lambda *a: None, lambda *a: ([], "", "groq"), lambda *a: (["nope", "css_basics"], "x", "groq")):
        goal = make_goal(db, "react", seed=1, proposer=proposer)
        assert plan_of(db, goal) == standard and goal.plan_source == "standard"


def test_proposer_not_called_when_everything_is_known(db):
    def boom(*a):
        raise AssertionError("proposer called with nothing to plan")

    goal = make_goal(db, "frontend", known=("html_basics", "css_basics"), proposer=boom)
    assert goal.status == "completed"


def fail_with(db, reviewer, wrong=("js_fetch",)):
    goal = make_goal(db, "react", known=JS_AND_HTML)
    item = main_item(db, goal, "react_data_fetching")
    for c in ("react_basics", "react_hooks"):
        take(db, main_item(db, goal, c))
    return goal, item, take_with(db, item, wrong, reviewer)


def take_with(db, item, wrong, reviewer):
    from app.engine.branching import submit_attempt
    from app.engine.test_builder import start_attempt
    from conftest import answers_for
    attempt = start_attempt(db, item, random.Random(0))
    return submit_attempt(db, attempt, answers_for(attempt, wrong), reviewer)


def test_reviewer_choice_is_validated_and_capped(db):
    ctx = {}

    def reviewer(concept, candidates, context):
        ctx.update(concept=concept, candidates=candidates, **context)
        return ["js_basics", "react_basics", "bogus", "js_async", "js_functions", "js_fetch"]

    goal, item, r = fail_with(db, reviewer)
    assert r["outcome"] == "branch_created" and item.status == "paused"
    assert ctx["concept"] == "react_data_fetching" and "react_basics" not in ctx["candidates"]  # passed: never a candidate
    assert ctx["wrong"] and ctx["scores"]["js_fetch"] == 0.0 and ctx["profile"] == {}
    # react_basics was passed and bogus is unknown; 4 valid picks capped at 3, in prerequisite order
    assert [i.concept_id for i in branch_items(db, r["branch_id"])] == ["js_basics", "js_functions", "js_async"]


def test_reviewer_nothing_valid_falls_back_to_gaps(db):
    for reviewer in (lambda *a: None, lambda *a: [], lambda *a: ["react_hooks", "nope"]):
        _, _, r = fail_with(db, reviewer)
        assert [i.concept_id for i in branch_items(db, r["branch_id"])] == ["js_fetch"]


def test_reviewer_may_add_a_branch_where_gaps_found_none(db):
    # failing only own-concept questions: find_gaps is empty (retry), but the reviewer may still send the learner back
    _, item, r = fail_with(db, lambda c, cands, ctx: ["js_fetch"], wrong=("react_data_fetching",))
    assert r["outcome"] == "branch_created"
    _, _, r = fail_with(db, None, wrong=("react_data_fetching",))
    assert r["outcome"] == "retry"


def test_build_test_uses_the_given_pool():
    def pool(cid):
        return [{"id": f"{cid}_x{k}", "concept_id": cid, "question": "q", "options": list("abcd"), "correct_index": 0,
                 "explanation": "e"} for k in range(10)]

    qs = build_test("mern_integration", rng=random.Random(0), pool=pool)
    assert len(qs) == 5 and all("_x" in q["id"] for q in qs)


def test_mern_goal_end_to_end_in_mock_mode(db):
    goal = make_goal(db, "mern")
    path = plan_of(db, goal)
    assert path == MERN and len(path) == 15 and "css_basics" not in path  # CSS is not a prerequisite of anything MERN
    for cid in path:
        assert take(db, main_item(db, goal, cid))["passed"]
    assert db.get(Goal, goal.id).status == "completed"
    assert {c.cluster_id for c in db.scalars(select(Certificate))} == {"mern"}
