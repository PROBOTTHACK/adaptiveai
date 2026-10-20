"""L5 live-mode pieces with the LLM faked: planner proposals, question pools and their API wiring (no network)."""
import json
import random
from datetime import date, timedelta

import httpx
import pytest

from app import config, llm, planner, questions
from app.engine import graph
from app.models import QuestionPool
from conftest import api_goal

PROFILE = {"level": "intermediate", "background": "Two years of Python backend work", "aims": "a todo app"}


def boom(*a, **k):
    raise AssertionError("LLM used in mock mode")


def mcq(n, concept="node"):
    return {"question": f"{concept} question {n}?", "options": [f"right {n}", f"w1 {n}", f"w2 {n}", f"w3 {n}"],
            "correct_index": 0, "explanation": "because"}


GOOD_SET = {"questions": [mcq(n) for n in range(10)]}


# --- planner ---

def test_planner_mock_never_calls_the_llm(monkeypatch):
    monkeypatch.setattr(llm, "complete_json", boom)
    assert planner.propose_path("mern", PROFILE, {}, ["node_basics"]) is None
    assert planner.propose_review("mern_integration", ["node_basics"], {}) is None


def test_planner_live_returns_proposals_and_sends_no_name(monkeypatch):
    sent = []

    def fake(system, user, model, **kw):
        sent.append(user)
        assert kw["budget_s"] == (config.PLAN_BUDGET_S if model is planner.PathPlan else config.REVIEW_BUDGET_S)
        return ({"concepts": ["node_basics"], "rationale": "Start server-side."} if model is planner.PathPlan
                else {"review": ["js_async"]}), "groq"

    monkeypatch.setattr(llm, "complete_json", fake)
    assert planner.propose_path("mern", PROFILE, {"js_basics": 1.0}, ["node_basics", "mern_integration"], mode="live") \
        == (["node_basics"], "Start server-side.", "groq")
    assert planner.propose_review("node_basics", ["js_async"], {"scores": {"js_async": 0.0}, "wrong": ["q?"],
                                                               "profile": PROFILE}, mode="live") == ["js_async"]
    assert "Level: intermediate" in sent[0] and "Python backend" in sent[0] and "JavaScript Basics" in sent[0]
    assert "node_basics: Node.js Fundamentals (requires: js_async)" in sent[0]
    assert "Promises & async/await 0%" in sent[1] and "- q?" in sent[1]


@pytest.mark.parametrize("result", [(None, "template"), RuntimeError("sdk blew up")], ids=["all-failed", "crash"])
def test_planner_failure_returns_none(monkeypatch, result):
    def fake(*a, **k):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(llm, "complete_json", fake)
    assert planner.propose_path("mern", PROFILE, {}, ["node_basics"], mode="live") is None
    assert planner.propose_review("node_basics", ["js_async"], {}, mode="live") is None


def test_path_plan_schema_is_enforced_through_complete_json(monkeypatch):
    monkeypatch.setenv("A_KEY", "k")
    llm._cooldown_until.clear()
    replies = [json.dumps({"concepts": [], "rationale": "x"}), json.dumps({"concepts": ["node_basics"], "rationale": "ok"})]

    def handler(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": replies.pop(0)}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    providers = [{"name": "a", "base_url": "https://a.test/v1", "key_env": "A_KEY", "model": "m"}]
    data, by = llm.complete_json("s", "u", planner.PathPlan, providers, client, sleep=lambda s: None)
    assert (data, by) == ({"concepts": ["node_basics"], "rationale": "ok"}, "a")  # empty plan rejected, repaired


# --- question pools ---

def test_mcq_validation_rejects_duplicate_options_and_short_sets():
    bad = mcq(1) | {"options": ["a", "A ", "b", "c"]}
    with pytest.raises(ValueError):
        questions.MCQ.model_validate(bad)
    with pytest.raises(ValueError):
        questions.QuestionSet.model_validate({"questions": [mcq(n) for n in range(4)]})
    assert questions.QuestionSet.model_validate(GOOD_SET)


def test_to_pool_shuffles_options_but_keeps_the_answer():
    pool = questions.to_pool("node_basics", "advanced", GOOD_SET, random.Random(3))
    assert len(pool) == 10 and pool[0]["id"] == "node_basics_a1" and pool[0]["concept_id"] == "node_basics"
    assert all(q["options"][q["correct_index"]] == f"right {n}" for n, q in enumerate(pool))
    assert len({q["correct_index"] for q in pool}) > 1


def test_level_of_defaults_to_beginner():
    assert questions.level_of(None) == questions.level_of({"level": "guru"}) == "beginner"
    assert questions.level_of(PROFILE) == "intermediate"


def test_warm_pool_mock_live_cache_and_fallback(db, monkeypatch):
    monkeypatch.setattr(questions, "generate_pool", boom)
    assert questions.warm_pool(db, "node_basics", "beginner") == "mock"
    assert questions.pool_for(db, "beginner")("node_basics") == graph.question_bank()["node_basics"]

    monkeypatch.setattr(questions, "generate_pool", lambda c, lv: (None, "template"))
    assert questions.warm_pool(db, "node_basics", "beginner", mode="live") == "template"
    monkeypatch.setattr(questions, "generate_pool", lambda c, lv: (_ for _ in ()).throw(RuntimeError("x")))
    assert questions.warm_pool(db, "node_basics", "beginner", mode="live") == "template"
    assert db.get(QuestionPool, ("node_basics", "beginner")) is None

    stored = questions.to_pool("node_basics", "beginner", GOOD_SET)
    monkeypatch.setattr(questions, "generate_pool", lambda c, lv: (stored, "groq"))
    assert questions.warm_pool(db, "node_basics", "beginner", mode="live") == "groq"
    monkeypatch.setattr(questions, "generate_pool", boom)
    assert questions.warm_pool(db, "node_basics", "beginner", mode="live") == "cached"
    assert questions.pool_for(db, "beginner")("node_basics") == stored
    assert questions.pool_for(db, "advanced")("node_basics") == graph.question_bank()["node_basics"]  # per level


def test_warm_pool_task_is_a_noop_in_mock(monkeypatch):
    monkeypatch.setattr(questions, "Session", boom)
    questions.warm_pool_task(None, "node_basics", "beginner")


def test_module_endpoint_warms_the_pool_on_the_requests_database(api, monkeypatch):
    client, make = api
    h, _, items = api_goal(client, "mern", known=())
    concept = items[0]["concept_id"]
    monkeypatch.setattr(config, "LLM_MODE", "live")
    monkeypatch.setattr(llm, "get_lesson", lambda db, cid: (llm.template_lesson(cid), "template"))
    pool = questions.to_pool(concept, "beginner", {"questions": [mcq(n, concept) for n in range(10)]})
    monkeypatch.setattr(questions, "generate_pool", lambda c, lv: (pool, "groq"))
    assert client.get(f"/items/{items[0]['id']}/module", headers=h).status_code == 200
    with make() as s:  # the test's in-memory DB, never the development database
        assert s.get(QuestionPool, (concept, "beginner")).served_by == "groq"


# --- API wiring ---

def new_goal(client, h, **extra):
    return client.post("/goals", headers=h, json={"cluster_id": "mern", "weekly_hours": 5,
                                                  "deadline": (date.today() + timedelta(days=30)).isoformat(), **extra})


def test_goal_profile_is_validated_and_exposed(api):
    client, _ = api
    h = {"X-User-Id": str(client.post("/login", json={"name": "p"}).json()["user_id"])}
    assert new_goal(client, h).json()["goal"]["level"] == "beginner"
    g = new_goal(client, h, profile=PROFILE).json()["goal"]
    assert (g["level"], g["plan_source"], g["plan_rationale"]) == ("intermediate", "standard", "")
    assert new_goal(client, h, profile={"level": "guru"}).status_code == 422
    assert new_goal(client, h, profile={"background": "x" * 301}).status_code == 422


def test_live_plan_reaches_the_path_endpoint(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    monkeypatch.setattr(llm, "complete_json",
                        lambda s, u, m, **k: ({"concepts": ["node_basics", "mern_integration", "js_basics"],
                                               "rationale": "Backend first."}, "groq"))
    h, goal_id, items = api_goal(client, "mern", known=())
    path = client.get(f"/goals/{goal_id}/path", headers=h).json()
    assert path["goal"]["plan_source"] == "groq" and path["goal"]["plan_rationale"] == "Backend first."
    # validated: js_basics moved before node_basics (transitive prerequisite), skipped prerequisites stay skipped
    assert [i["concept_id"] for i in items] == ["js_basics", "node_basics", "mern_integration"]


def test_test_start_and_grading_use_the_cached_pool(api):
    client, make = api
    h, _, items = api_goal(client, "mern", known=())
    first = items[0]["concept_id"]  # html_basics or js_basics: no prerequisites -> 5 own questions
    pool = questions.to_pool(first, "beginner", {"questions": [mcq(n, first) for n in range(10)]})
    with make() as s:
        s.add(QuestionPool(concept_id=first, level="beginner", questions=pool, served_by="groq"))
        s.commit()
    att = client.post(f"/items/{items[0]['id']}/test/start", headers=h).json()
    key = {q["id"]: q["correct_index"] for q in pool}
    assert {q["id"] for q in att["questions"]} <= set(key) and "correct_index" not in att["questions"][0]
    r = client.post(f"/items/{items[0]['id']}/test/submit", headers=h,
                    json={"attempt_id": att["attempt_id"], "answers": {q["id"]: key[q["id"]] for q in att["questions"]}})
    assert r.json()["passed"] and r.json()["outcome"] == "advance"
