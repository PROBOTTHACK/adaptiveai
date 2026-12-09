"""M3: Curriculum Architect agent + roadmap goal API (mock mode, or live with a faked provider; no network)."""
import json
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import select

from app import config, llm
from app.agents import curriculum
from app.llm import router
from app.models import AgentRun, Goal

AI_GOAL = "I want to be an AI Engineer in 3 months"
BAD_SYNTH = json.loads((router.FIXTURES_DIR / "bad" / "skill_synthesis.json").read_text("utf-8"))
PROVIDER = {"name": "fake", "base_url": "https://fake.test/v1", "key_env": "FAKE_KEY", "model": "m",
            "min_interval": 0.001}


def login(client, name="ada"):
    return {"X-User-Id": str(client.post("/login", json={"name": name}).json()["user_id"])}


def roadmap(client, h, text=AI_GOAL, **extra):
    return client.post("/goals", headers=h, json={"goal_text": text, "weekly_hours": 12, **extra})


def fake_llm(monkeypatch, synth=None, parse=None, sent=None):
    """complete_json fake: answers per schema with the fixtures (or the given data); records prompts."""
    def fake(system, user, model, **kw):
        if sent is not None:
            sent.append(system + "\n" + user)
        kw["meta"].update(model="m1")
        if model is curriculum.ParsedGoal:
            return parse or router.load_fixture("goal_parse"), "groq"
        return synth or router.load_fixture("skill_synthesis"), "gemini"

    monkeypatch.setattr(llm, "complete_json", fake)


def provider_replying(monkeypatch, reply_for):
    """One fake provider over httpx; reply_for(request_text) -> (status, content)."""
    monkeypatch.setattr(llm, "load_providers", lambda path=None: [PROVIDER])
    monkeypatch.setenv("FAKE_KEY", "k")
    llm._cooldown_until.clear()
    llm._last_call.clear()
    real = httpx.Client

    def handler(req):
        status, content = reply_for(req.content.decode())
        return httpx.Response(status, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(llm.httpx, "Client", lambda *a, **k: real(transport=httpx.MockTransport(handler)))


# --- agent ---

@pytest.mark.parametrize("text,template", [(AI_GOAL, "ai_engineer"), ("Data analyst by summer", "data_analyst"),
                                           ("backend engineer in 10 weeks", "backend_developer"),
                                           ("MERN full stack developer in 4 months", "fullstack_mern")])
def test_mock_mode_uses_the_matching_template(monkeypatch, text, template):
    def boom(*a, **k):
        raise AssertionError("LLM used in mock mode")

    monkeypatch.setattr(llm, "complete_json", boom)
    res = curriculum.run(text, 10, today=date(2026, 12, 9))
    assert res.source == f"template:{template}" and res.data["parsed"]["template"] == template
    assert res.data["plan"]["nodes"] and res.rationale


def test_unknown_role_in_mock_mode_explains_what_works():
    with pytest.raises(ValueError, match="Try one of: AI Engineer"):
        curriculum.run("become a pastry chef", 5)


def test_live_proposal_is_validated_and_used(monkeypatch):
    sent = []
    fake_llm(monkeypatch, sent=sent)
    res = curriculum.run("become a pastry chef", 10, profile={"level": "advanced", "background": "bakery owner"},
                         mode="live")
    assert res.source == "gemini" and res.data["plan"]["role"] == "Data Analyst"  # the fixture's plan
    assert res.data["parsed"]["source"] == "groq" and res.data["parsed"]["role"] == "AI Engineer"
    assert all(n["week_start"] for n in res.data["plan"]["nodes"])
    assert "Level: advanced" in sent[0] and "bakery owner" in sent[1] and "pastry chef" in sent[1]


def test_live_parse_never_overrides_the_text_or_deadline(monkeypatch):
    fake_llm(monkeypatch, parse={"role": "Chef", "horizon_weeks": 40})
    res = curriculum.run(AI_GOAL, 10, mode="live", today=date(2026, 12, 9))
    assert (res.data["parsed"]["role"], res.data["parsed"]["horizon_weeks"]) == ("AI Engineer", 13)
    res = curriculum.run("become a data analyst", 10, mode="live", today=date(2026, 12, 9))
    assert res.data["parsed"]["horizon_weeks"] == 40 and res.data["parsed"]["horizon_from"] == "llm"


@pytest.mark.parametrize("case", BAD_SYNTH, ids=[c["why"] for c in BAD_SYNTH])
def test_bad_synthesis_output_falls_back_to_the_template(monkeypatch, case):
    good_parse = json.dumps(router.load_fixture("goal_parse"))
    provider_replying(monkeypatch, lambda body: (200, case["output"] if "curriculum architect" in body else good_parse))
    res = curriculum.run(AI_GOAL, 12, mode="live")
    assert res.source == "template:ai_engineer" and res.data["parsed"]["source"] == "fake"


def test_cyclic_proposal_is_repaired_not_rejected(monkeypatch):
    plan = router.load_fixture("skill_synthesis")
    plan["nodes"][0]["prereqs"] = [plan["nodes"][-1]["key"]]  # spreadsheets <- capstone: a cycle
    fake_llm(monkeypatch, synth=plan)
    res = curriculum.run(AI_GOAL, 12, mode="live")
    assert res.source == "gemini" and "circular" in res.data["plan"]["rationale"]


def test_always_failing_provider_falls_back_to_heuristics_and_template(monkeypatch):
    provider_replying(monkeypatch, lambda body: (500, "upstream exploded"))
    res = curriculum.run(AI_GOAL, 12, mode="live")
    assert res.source == "template:ai_engineer" and res.data["parsed"]["source"] == "heuristic"


# --- API ---

def test_acceptance_ai_engineer_roadmap_and_honest_warning(api):
    client, _ = api
    h = login(client)
    body = roadmap(client, h).json()
    assert body["job"]["type"] == "build_curriculum" and body["goal"]["curriculum_status"] == "building"
    cur = client.get(f"/goals/{body['goal']['id']}/curriculum", headers=h).json()  # the job ran after the response
    goal = cur["goal"]
    assert cur["status"] == "ready" and goal["curriculum_status"] == "ready"
    assert (goal["kind"], goal["cluster_name"], goal["horizon_weeks"], goal["cluster_id"]) == \
        ("roadmap", "AI Engineer", 13, "ai_engineer")
    assert goal["deadline"] == (date.today() + timedelta(weeks=13)).isoformat()
    assert cur["fits"] and cur["warnings"] == [] and 1 <= len(cur["weeks"]) <= 13
    assert cur["source"] == "template:ai_engineer" and cur["nodes"][-1]["kind"] == "project"
    assert {k for w in cur["weeks"] for k in w["starts"]} == {n["key"] for n in cur["nodes"]}
    assert "correct_index" not in json.dumps(body)

    slow_id = roadmap(client, h, weekly_hours=5).json()["goal"]["id"]
    slow = client.get(f"/goals/{slow_id}/curriculum", headers=h).json()
    assert not slow["fits"] and "isn't realistic" in slow["warnings"][0]
    again = client.get(f"/goals/{body['goal']['id']}/curriculum", headers=h).json()
    assert again["nodes"] == cur["nodes"] and again["version"] == 1
    job = client.get(f"/jobs/{body['job']['id']}", headers=h).json()
    assert (job["status"], job["progress"]["done"], job["progress"]["of"]) == ("done", 5, 5)
    assert cur["evidence_kind"] == "sample" and len(cur["sources"]) == 6
    topics = [n for n in cur["nodes"] if n["kind"] == "topic"]
    assert all(n["evidence"]["of"] == 6 and n["evidence"]["mentioned_in"] >= 1 for n in topics)
    assert all("content" not in x for x in cur["sources"])  # page text never leaves the server


def test_roadmap_goal_errors_and_isolation(api):
    client, make = api
    h = login(client)
    r = roadmap(client, h, text="become a pastry chef")
    assert r.status_code == 422 and "Try one of" in r.json()["detail"]
    assert roadmap(client, h, deadline=date.today().isoformat()).status_code == 422  # deadline not in the future
    with make() as s:
        assert s.scalars(select(Goal)).all() == []  # nothing half-built is left behind
    for bad in ({"weekly_hours": 5}, {"cluster_id": "mern", "goal_text": "AI Engineer", "weekly_hours": 5,
                                      "deadline": "2030-01-01"}, {"cluster_id": "mern", "weekly_hours": 5}):
        assert client.post("/goals", headers=h, json=bad).status_code == 422
    goal_id = roadmap(client, h).json()["goal"]["id"]
    assert client.post(f"/goals/{goal_id}/diagnostic", headers=h, json={"answers": {}}).status_code == 409
    assert client.get(f"/goals/{goal_id}/path", headers=h).status_code == 200  # M8c: same path shape as tracks
    assert client.get(f"/goals/{goal_id}/curriculum", headers=login(client, "eve")).status_code == 404
    assert [g["kind"] for g in client.get("/goals", headers=h).json()] == ["roadmap"]


def test_track_goals_still_work_and_expose_their_curriculum(api):
    client, _ = api
    h = login(client)
    body = client.post("/goals", headers=h, json={"cluster_id": "react", "weekly_hours": 5,
                                                  "deadline": (date.today() + timedelta(days=30)).isoformat()}).json()
    assert body["goal"]["kind"] == "track" and body["diagnostic"]
    cur = client.get(f"/goals/{body['goal']['id']}/curriculum", headers=h).json()
    assert cur["source"] == "template:mern" and cur["weeks"] == [] and cur["nodes"]


def test_live_roadmap_logs_agent_runs_and_sends_no_name(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    sent = []
    fake_llm(monkeypatch, parse={"role": "Pastry Chef", "horizon_weeks": None}, sent=sent)
    h = login(client, "Zelda Quintana-Unique")
    body = roadmap(client, h, text="become a pastry chef").json()
    cur = client.get(f"/goals/{body['goal']['id']}/curriculum", headers=h).json()
    assert cur["source"] == "gemini" and cur["goal"]["cluster_id"] == "learned:pastry_chef"  # its role pack
    assert cur["goal"]["cluster_name"] == "Pastry Chef"
    with make() as s:
        runs = list(s.scalars(select(AgentRun).order_by(AgentRun.id)))
    assert [(r.task, r.agent, r.goal_id, r.ok) for r in runs][:2] == [
        ("goal_parse", "curriculum", body["goal"]["id"], True), ("skill_synthesis", "curriculum", body["goal"]["id"], True)]
    assert {r.task for r in runs[2:]} <= {"node_questions", "node_verify"}  # follow-up question jobs (kept even if they fail)
    assert not any("Zelda" in p or "Quintana" in p for p in sent)
