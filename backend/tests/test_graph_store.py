"""M1: per-goal graph in the DB (GraphView), role template, plan checks, lazy backfill for old goals."""
import copy
import random
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app import role_templates
from app.engine import graph
from app.engine.graph_store import GraphView, check_plan, store_plan, view_for_goal
from app.engine.path_builder import build_path
from app.engine.test_builder import start_attempt
from app.models import Curriculum, Goal, Node, NodeEdge, PathItem, Subtopic, User
from tests.conftest import make_goal


def _bare_goal(db, cluster="react") -> Goal:
    """A goal row without a curriculum, as a database from before M1 has it."""
    user = User(name="legacy")
    db.add(user)
    db.flush()
    goal = Goal(user_id=user.id, cluster_id=cluster, deadline=date.today() + timedelta(days=30), weekly_hours=5,
                diagnostic=[], profile={})
    db.add(goal)
    db.flush()
    return goal


@pytest.mark.parametrize("cluster", sorted(graph.clusters()))
def test_graph_view_matches_static_graph_for_every_cluster(db, cluster):
    view = view_for_goal(db, make_goal(db, cluster))
    targets = graph.target_concepts(cluster)
    assert view.target_concepts() == view.target_concepts(cluster) == targets
    assert view.cluster_concepts() == view.core_concepts() == graph.cluster_concepts(cluster)
    for cid in targets:
        assert view.prereqs(cid) == graph.prereqs(cid)
        assert view.ancestors(cid) == graph.ancestors(cid)
        assert view.concept_name(cid) == graph.concept_name(cid)
        assert view.node_subtopics(cid) == []
    shuffled = targets[::-1]
    assert view.preferred_order(shuffled) == graph.preferred_order(shuffled)
    assert view.topo_order(set(targets)) == graph.topo_order(set(targets))


def test_create_goal_stores_the_mern_template_as_its_curriculum(db):
    goal = make_goal(db, "react")
    cur = db.scalar(select(Curriculum).where(Curriculum.goal_id == goal.id))
    assert (cur.version, cur.active, cur.source, cur.role) == (1, True, "template:mern", "React Mastery")
    nodes = {n.key: n for n in db.scalars(select(Node).where(Node.curriculum_id == cur.id))}
    assert list(nodes) == graph.target_concepts("react")
    assert {k for k, n in nodes.items() if n.priority == "must_have"} == set(graph.cluster_concepts("react"))
    n_edges = db.scalar(select(func.count()).select_from(NodeEdge).join(Node, Node.id == NodeEdge.node_id)
                        .where(Node.curriculum_id == cur.id))
    assert n_edges == sum(len(graph.prereqs(c)) for c in nodes)


def test_mern_template_rejects_unknown_cluster():
    with pytest.raises(ValueError):
        role_templates.mern_plan("nope")
    with pytest.raises(ValueError):
        role_templates.template_plan("ai_engineer", "x")


def _plan(**node_overrides):
    plan = {"role": "R", "nodes": [{"key": "a", "title": "A", "prereqs": [], "priority": "must_have"},
                                   {"key": "b", "title": "B", "prereqs": ["a"], "priority": "nice_to_have"}]}
    for key, value in node_overrides.items():
        plan["nodes"][1][key] = value
    return plan


BAD_PLANS = {
    "no nodes": {"role": "R", "nodes": []},
    "duplicate key": _plan(key="a"),
    "empty key": _plan(key=" "),
    "unknown prereq": _plan(prereqs=["ghost"]),
    "self prereq": _plan(prereqs=["b"]),
    "bad priority": _plan(priority="optional"),
    "duplicate subtopics": _plan(subtopics=["x", "x"]),
    "no must_have": {"role": "R", "nodes": [{"key": "a", "prereqs": [], "priority": "nice_to_have"}]},
    "cycle": {"role": "R", "nodes": [{"key": "a", "prereqs": ["c"]}, {"key": "b", "prereqs": ["a"]},
                                     {"key": "c", "prereqs": ["b"]}]},
}


@pytest.mark.parametrize("name", BAD_PLANS)
def test_check_plan_rejects_malformed_graphs(db, name):
    with pytest.raises(ValueError):
        check_plan(BAD_PLANS[name])
    goal = _bare_goal(db)
    with pytest.raises(ValueError):
        store_plan(db, goal.id, BAD_PLANS[name], "test")
    assert db.scalar(select(func.count()).select_from(Curriculum)) == 0  # nothing stored


def test_store_plan_versions_and_subtopics(db):
    goal = _bare_goal(db)
    first = store_plan(db, goal.id, _plan(), "heuristic")
    plan = _plan(subtopics=["closures", {"key": "this_kw", "title": "The this keyword"}])
    second = store_plan(db, goal.id, plan, "groq/model")
    db.refresh(first)
    assert (first.active, second.active, second.version) == (False, True, 2)
    view = GraphView(db, goal.id)
    assert view.curriculum.id == second.id
    assert view.node_subtopics("b") == ["s0", "this_kw"]
    assert db.scalar(select(Subtopic.title).where(Subtopic.key == "this_kw")) == "The this keyword"
    assert view.core_concepts() == ["a"] and view.prereqs("b") == ["a"]


def test_graph_view_without_curriculum_raises(db):
    with pytest.raises(LookupError):
        GraphView(db, _bare_goal(db).id)


def test_goal_from_before_m1_gets_the_template_lazily(db):
    goal = _bare_goal(db, "react")
    items = build_path(db, goal)  # the engine asks for the graph; the template is stored on first use
    assert [i.concept_id for i in items] == graph.target_concepts("react")
    assert db.scalar(select(func.count()).select_from(Curriculum).where(Curriculum.goal_id == goal.id)) == 1
    view_for_goal(db, goal)
    assert db.scalar(select(func.count()).select_from(Curriculum).where(Curriculum.goal_id == goal.id)) == 1


def test_engine_reads_the_goals_graph_not_the_static_file(db):
    """A goal whose stored graph drops react_data_fetching's prerequisites gets tests with own-concept questions only."""
    goal = make_goal(db, "react", known=("html_basics", "js_basics", "js_functions", "js_async", "js_fetch",
                                         "react_basics", "react_hooks"))
    plan = copy.deepcopy(role_templates.mern_plan("react"))
    for n in plan["nodes"]:
        if n["key"] == "react_data_fetching":
            n["prereqs"], n["title"] = [], "Fetching data (custom)"
    store_plan(db, goal.id, plan, "test")
    item = db.scalar(select(PathItem).where(PathItem.goal_id == goal.id, PathItem.concept_id == "react_data_fetching"))
    attempt = start_attempt(db, item, random.Random(0))
    assert {q["concept_id"] for q in attempt.questions} == {"react_data_fetching"}
    assert graph.prereqs("react_data_fetching")  # the static catalog still has them
    assert view_for_goal(db, goal).concept_name("react_data_fetching") == "Fetching data (custom)"
