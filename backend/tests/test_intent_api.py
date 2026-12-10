"""M9b: intent router API (POST /goals/{id}/intent, .../confirm). Mock mode = keyword heuristic unless stated."""
import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from app import llm
from app.agents import intent, monitor
from app.llm import router
from app.models import AgentRun, Decision, Goal
from test_monitor_api import DAY, at, mern, started_weeks_ago
from test_nodes_api import node, take
from test_roadmap import login, provider_replying

BAD = json.loads((router.FIXTURES_DIR / "bad" / "intent_route.json").read_text("utf-8"))


def ask(client, h, goal_id, text):
    return client.post(f"/goals/{goal_id}/intent", headers=h, json={"text": text})


def confirm(client, h, goal_id, decision_id):
    return client.post(f"/goals/{goal_id}/intent/{decision_id}/confirm", headers=h)


def test_test_out_proposal_is_stored_then_carried_out_once(api, monkeypatch):
    client, make = api
    at(monkeypatch, DAY)
    h = login(client)
    goal_id, cur = mern(client, h)
    html = node(cur, "html_basics")
    out = ask(client, h, goal_id, f"I already know {html['title']}").json()
    assert out["action"] == "test_out" and out["source"] == "heuristic" and out["topic"]["node_id"] == html["id"]
    assert out["confirm_text"].startswith(f"Take the test-out for {html['title']}?")
    with make() as s:
        d = s.get(Decision, out["decision_id"])
        assert (d.kind, d.agent, d.accepted, d.output["node"]) == ("intent", "intent", False, "html_basics")
    done = confirm(client, h, goal_id, out["decision_id"])
    assert done.status_code == 200 and done.json()["navigate"] == html["id"]
    assert confirm(client, h, goal_id, out["decision_id"]).status_code == 409
    why = client.get(f"/goals/{goal_id}/decisions", headers=h, params={"node": html["id"]}).json()
    assert why[0]["kind"] == "intent" and why[0]["title"] == "Your request was carried out"


def test_test_out_after_the_diagnostic_becomes_open(api, monkeypatch):
    client, make = api
    at(monkeypatch, DAY)
    h = login(client)
    goal_id, cur = mern(client, h)
    html = node(cur, "html_basics")
    take(client, make, h, html["id"], "diagnostic")
    out = ask(client, h, goal_id, f"skip {html['title']}").json()
    assert out["action"] == "open" and "can't be tested out now" in out["note"]


def test_weekly_hours_change_after_confirm_only(api, monkeypatch):
    client, make = api
    at(monkeypatch, DAY)
    h = login(client)
    goal_id, _ = mern(client, h)
    out = ask(client, h, goal_id, "I only have 5 hours a week now").json()
    assert out["action"] == "set_weekly_hours" and out["hours"] == 5
    with make() as s:
        assert s.get(Goal, goal_id).weekly_hours == 12  # nothing changes before the learner confirms
    assert confirm(client, h, goal_id, out["decision_id"]).json()["hours"] == 5
    assert client.get(f"/goals/{goal_id}/curriculum", headers=h).json()["goal"]["weekly_hours"] == 5
    assert ask(client, h, goal_id, "200 hours a week").json()["action"] == "unknown"


def test_explain_unknown_and_input_checks(api, monkeypatch):
    client, make = api
    at(monkeypatch, DAY)
    h = login(client)
    goal_id, _ = mern(client, h)
    out = ask(client, h, goal_id, "why am I on this detour?").json()
    assert out["action"] == "explain" and out["topic"] is None
    assert confirm(client, h, goal_id, out["decision_id"]).json()["why"] == {"node_id": None}
    unknown = ask(client, h, goal_id, "tell me a joke").json()
    assert unknown["action"] == "unknown" and unknown["decision_id"] is None and len(unknown["examples"]) == 4
    assert ask(client, h, goal_id, "   ").status_code == 422
    assert ask(client, h, goal_id, "x" * 301).status_code == 422


def test_replan_on_request_offers_even_without_being_behind_for_days(api, monkeypatch):
    client, make = api
    h = login(client)
    at(monkeypatch, DAY)
    goal_id, cur = mern(client, h)
    started_weeks_ago(make, goal_id, weeks=10, deadline_in_days=28)  # behind today, but not for 3 days yet
    assert client.get(f"/goals/{goal_id}/monitor", headers=h).json()["replan"] is None
    out = ask(client, h, goal_id, "redo my plan").json()
    assert out["action"] == "replan"
    done = confirm(client, h, goal_id, out["decision_id"]).json()
    assert done["replan"] is not None and done["replan"]["dropped"] and "re-plan is ready" in done["message"]
    at(monkeypatch, DAY + timedelta(days=1))
    shown = client.get(f"/goals/{goal_id}/monitor", headers=h).json()["replan"]
    assert shown["decision_id"] == done["replan"]["decision_id"]  # the requested offer stays on the Monitor panel
    client.post(f"/goals/{goal_id}/replan/dismiss", headers=h, json={"decision_id": shown["decision_id"]})
    assert client.get(f"/goals/{goal_id}/monitor", headers=h).json()["replan"] is None  # "Not now" still snoozes


def test_ownership(api, monkeypatch):
    client, make = api
    at(monkeypatch, DAY)
    h, other = login(client), login(client, "bob")
    goal_id, _ = mern(client, h)
    out = ask(client, h, goal_id, "redo my plan").json()
    assert ask(client, other, goal_id, "redo my plan").status_code == 404
    assert confirm(client, other, goal_id, out["decision_id"]).status_code == 404
    other_goal, _ = mern(client, other)
    assert confirm(client, other, other_goal, out["decision_id"]).status_code == 404


def mern_goal(db):
    goal = Goal(user_id=1, cluster_id="x", deadline=DAY, weekly_hours=12, kind="roadmap", goal_text="Ada's plan")
    db.add(goal)
    db.flush()
    return goal


TOPS = [{"id": 7, "key": "html_basics", "title": "HTML Basics", "kind": "topic"},
        {"id": 8, "key": "js_basics", "title": "JavaScript Basics", "kind": "topic"}]


@pytest.fixture
def roadmap_state(monkeypatch):
    monkeypatch.setattr(intent, "_state", lambda db, goal: (TOPS, {"html_basics": "pending_diagnostic",
                                                                   "js_basics": "locked"}))


def test_live_proposal_uses_the_model_and_never_sends_the_learner(db, monkeypatch, roadmap_state):
    goal = mern_goal(db)
    sent = []

    def complete(system, user, schema, **kw):
        sent.append(system + user)
        kw["meta"].update(model="m1")
        return router.load_fixture("intent_route"), "groq"
    monkeypatch.setattr(llm, "complete_json", complete)
    out = intent.route(db, goal, "HTML is easy for me, let me prove it", mode="live")
    assert (out["action"], out["source"], out["topic"]["key"]) == ("test_out", "groq", "html_basics")
    assert "Ada" not in sent[0] and "HTML Basics" in sent[0]
    assert [(r.task, r.agent) for r in db.scalars(select(AgentRun))] == [("intent_route", "intent")]


@pytest.mark.parametrize("case", BAD, ids=[c["why"] for c in BAD])
def test_bad_model_output_falls_back_to_the_heuristic(db, monkeypatch, roadmap_state, case):
    goal = mern_goal(db)
    provider_replying(monkeypatch, lambda body: (200, case["output"]))
    out = intent.route(db, goal, "I already know HTML Basics", mode="live")
    assert (out["action"], out["source"]) == ("test_out", "heuristic")


def test_a_made_up_topic_from_the_model_falls_back(db, monkeypatch, roadmap_state):
    goal = mern_goal(db)
    provider_replying(monkeypatch, lambda body: (200, json.dumps({"action": "open", "topic": "kubernetes"})))
    out = intent.route(db, goal, "open javascript basics", mode="live")
    assert (out["action"], out["source"], out["topic"]["key"]) == ("open", "heuristic", "js_basics")


def test_examples_use_this_roadmaps_topics(api, monkeypatch):
    client, make = api
    at(monkeypatch, DAY)
    h = login(client)
    goal_id, cur = mern(client, h)
    first = next(n for n in cur["nodes"] if n["status"] == "pending_diagnostic" and n["kind"] != "project")
    out = client.get(f"/goals/{goal_id}/intent/examples", headers=h).json()
    assert out[0] == f"I already know {first['title']}" and len(out) == 4
    assert client.get(f"/goals/{goal_id}/intent/examples", headers=login(client, "bob")).status_code == 404
