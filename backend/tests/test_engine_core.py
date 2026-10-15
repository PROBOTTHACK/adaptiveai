"""Grader, test composition, graph/path and pacing."""
import random
from datetime import date, timedelta

import pytest

from app.engine import graph
from app.engine.grader import grade
from app.engine.pacing import goal_pacing, pacing_status
from app.engine.test_builder import build_test, start_attempt, strip_answers
from app.models import PathItem
from tests.conftest import JS_AND_HTML, main_item, make_goal, take


def _q(qid, concept, correct=0):
    return {"id": qid, "concept_id": concept, "correct_index": correct, "explanation": ""}


# ---- grader ----
def test_grader_pass_rule():
    qs = [_q("a1", "a"), _q("a2", "a"), _q("a3", "a"), _q("p1", "p"), _q("r1", "r")]
    right = {q["id"]: 0 for q in qs}
    assert grade(qs, right).passed
    # 4/5 = 0.8 overall but prereq p = 0 < 0.5 -> fail
    r = grade(qs, {**right, "p1": 1})
    assert r.overall == pytest.approx(0.8) and r.concept_scores["p"] == 0 and not r.passed
    # own concept 2/3 = 0.67 >= 0.5 and overall 0.8 -> pass
    assert grade(qs, {**right, "a1": 1}).passed
    # 3/5 = 0.6 overall -> fail
    assert not grade(qs, {**right, "a1": 1, "a2": 1}).passed
    # missing answers count as wrong
    assert not grade(qs, {}).passed


def test_grader_boundary_exactly_70_percent():
    qs = [_q(f"a{i}", "a") for i in range(10)]
    ans = {q["id"]: 0 for q in qs}
    ans.update({"a0": 1, "a1": 1, "a2": 1})
    assert grade(qs, ans).overall == pytest.approx(0.7) and grade(qs, ans).passed


# ---- test composition ----
def test_composition_three_own_plus_prereqs():
    qs = build_test("react_data_fetching", rng=random.Random(1))
    concepts = sorted(q["concept_id"] for q in qs)
    assert concepts == ["js_fetch", "react_data_fetching", "react_data_fetching", "react_data_fetching", "react_hooks"]
    assert len({q["id"] for q in qs}) == 5


def test_composition_no_prereqs_uses_five_own():
    qs = build_test("html_basics", rng=random.Random(1))
    assert len(qs) == 5 and {q["concept_id"] for q in qs} == {"html_basics"}


def test_composition_avoids_repeats(db):
    goal = make_goal(db, known=JS_AND_HTML)
    item = main_item(db, goal, "react_basics")
    first = start_attempt(db, item, random.Random(0))
    second = start_attempt(db, item, random.Random(1))
    own = lambda a: {q["id"] for q in a.questions if q["concept_id"] == "react_basics"}
    unused = {q["id"] for q in graph.question_bank()["react_basics"]} - own(first)
    assert unused <= own(second)  # both fresh own questions are used before any repeat
    for pre in ("js_functions", "html_basics"):
        ids = lambda a: {q["id"] for q in a.questions if q["concept_id"] == pre}
        assert not ids(first) & ids(second)


def test_strip_answers_hides_correct_index():
    safe = strip_answers(build_test("js_fetch"))
    assert all("correct_index" not in q and "explanation" not in q for q in safe)


def test_cannot_start_locked_item(db):
    goal = make_goal(db)
    locked = db.query(PathItem).filter_by(goal_id=goal.id, status="locked").first()
    with pytest.raises(ValueError):
        start_attempt(db, locked)


# ---- graph / path ----
def test_target_concepts_topological():
    order = graph.target_concepts("react")
    assert set(order) == {"html_basics", "js_basics", "js_functions", "js_async", "js_fetch",
                          "react_basics", "react_hooks", "react_data_fetching"}
    for cid in order:
        assert all(order.index(p) < order.index(cid) for p in graph.prereqs(cid))


def test_path_skips_diagnostic_correct_and_is_ordered(db):
    goal = make_goal(db, known={"js_basics", "html_basics"})
    items = db.query(PathItem).filter_by(goal_id=goal.id).order_by(PathItem.position).all()
    concepts = [i.concept_id for i in items]
    assert "js_basics" not in concepts and "html_basics" not in concepts
    assert concepts == [c for c in graph.target_concepts("react") if c in concepts]
    assert [i.status for i in items] == ["available"] + ["locked"] * (len(items) - 1)
    assert all(i.kind == "main" and i.depth == 0 for i in items)


def test_all_known_completes_goal(db):
    goal = make_goal(db, cluster="frontend", known={"html_basics", "css_basics"})
    assert goal.status == "completed"


def test_main_pass_unlocks_next(db):
    goal = make_goal(db, known=JS_AND_HTML)
    take(db, main_item(db, goal, "react_basics"))
    assert main_item(db, goal, "react_hooks").status == "available"
    assert main_item(db, goal, "react_data_fetching").status == "locked"


# ---- pacing ----
def test_pacing_status():
    today = date(2026, 1, 1)
    # 3 items * 2h = 6h; 14 days = 2 weeks * 5h = 10h
    assert pacing_status(3, today + timedelta(days=14), 5, today)["status"] == "on_track"
    # 3 items = 6h; 7 days * 2h/week = 2h
    assert pacing_status(3, today + timedelta(days=7), 2, today)["status"] == "behind"
    # past deadline -> weeks_left uses 1 day
    assert pacing_status(1, today - timedelta(days=3), 5, today)["weeks_left"] == pytest.approx(1 / 7, abs=0.01)


def test_goal_pacing_progress(db):
    goal = make_goal(db, known=JS_AND_HTML)
    take(db, main_item(db, goal, "react_basics"))
    p = goal_pacing(db, goal, today=date.today())
    assert p["progress_pct"] == 33 and p["remaining_items"] == 2 and p["status"] == "on_track"
