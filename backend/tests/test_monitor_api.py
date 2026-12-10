"""M8b acceptance: Learner Monitor, coach note and re-plan (FULL_SPEC 2.6, 6.6, 6.7; demo F). Mock mode unless
stated. Dates are injected through `agents.monitor.today`."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app import config, llm
from app.agents import monitor, replanner
from app.llm import router
from app.models import AgentRun, Curriculum, Goal, LearnerSignal, NodeQuestionPool
from test_nodes_api import node, take
from test_roadmap import login, provider_replying, roadmap

MERN = "MERN full stack developer in 4 months"
DAY = date(2026, 12, 9)
BAD_COACH = json.loads((router.FIXTURES_DIR / "bad" / "coach_note.json").read_text("utf-8"))


def at(monkeypatch, day):
    monkeypatch.setattr(monitor, "today", lambda: day)


def started_weeks_ago(make, goal_id, weeks, deadline_in_days):
    """Move the roadmap's start into the past and its deadline close: the learner is now far behind."""
    with make() as s:
        for c in s.scalars(select(Curriculum).where(Curriculum.goal_id == goal_id)):
            c.created_at = datetime.combine(DAY - timedelta(weeks=weeks), datetime.min.time(), tzinfo=timezone.utc)
        s.get(Goal, goal_id).deadline = DAY + timedelta(days=deadline_in_days)
        s.commit()


def mern(client, h):
    goal_id = roadmap(client, h, text=MERN).json()["goal"]["id"]
    return goal_id, client.get(f"/goals/{goal_id}/curriculum", headers=h).json()


def test_a_fresh_roadmap_is_on_track(api, monkeypatch):
    client, make = api
    at(monkeypatch, datetime.now(timezone.utc).date())  # UTC, like the stored timestamps
    h = login(client)
    goal_id, _ = mern(client, h)
    out = client.get(f"/goals/{goal_id}/monitor", headers=h).json()
    assert out["pace"] == {"ratio": 1.0, "status": "on_track", "done_hours": 0, "planned_hours": 0, "behind_days": 0}
    assert out["coach"]["source"] == "template" and out["coach"]["action"] == "none" and out["replan"] is None
    assert out["engagement"] == 0 and out["struggle"] == [] and out["week"] == 1


def test_demo_f_behind_for_7_days_offers_a_replan_that_keeps_must_haves(api, monkeypatch):
    client, make = api
    h = login(client)
    at(monkeypatch, DAY)
    goal_id, cur = mern(client, h)
    _, res = take(client, make, h, node(cur, "html_basics")["id"], "diagnostic")
    assert res["outcome"] == "skipped"
    js = node(cur, "js_basics")
    client.post(f"/nodes/{js['id']}/learn", headers=h)
    first_lesson = client.get(f"/nodes/{js['id']}/syllabus", headers=h).json()["lessons"][0]["key"]
    client.post(f"/nodes/{js['id']}/lessons/{first_lesson}/complete", headers=h, json={"minutes_spent": 30})
    started_weeks_ago(make, goal_id, weeks=10, deadline_in_days=3 * 7 + 7)

    for i in range(7):  # a week of visits while far behind
        at(monkeypatch, DAY + timedelta(days=i))
        out = client.get(f"/goals/{goal_id}/monitor", headers=h).json()
        assert out["pace"]["status"] == "behind" and out["pace"]["behind_days"] == i + 1
        assert (out["replan"] is not None) == (i + 1 >= config.REPLAN_BEHIND_DAYS)
    offer = out["replan"]
    assert offer["dropped"] == [node(cur, "css_basics")["title"]] and offer["source"] == "heuristic"
    assert out["coach"]["action"] == "drop_optional"
    again = client.get(f"/goals/{goal_id}/monitor", headers=h).json()["replan"]
    assert again["decision_id"] == offer["decision_id"]  # the same pending offer, not a new one

    accepted = client.post(f"/goals/{goal_id}/replan/accept", headers=h, json={"decision_id": offer["decision_id"]})
    assert accepted.status_code == 200 and accepted.json()["curriculum_version"] == 2
    v2 = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
    keys = {n["key"] for n in v2["nodes"]}
    assert v2["version"] == 2 and "css_basics" not in keys
    assert {n["key"] for n in cur["nodes"] if n["priority"] == "must_have"} <= keys  # must-haves intact
    assert node(v2, "html_basics")["status"] == "skipped" and node(v2, "js_basics")["status"] == "open"
    detail = client.get(f"/nodes/{node(v2, 'js_basics')['id']}", headers=h).json()
    assert detail["lessons"]["done"] == 1  # lesson progress carried over by key
    after = client.get(f"/goals/{goal_id}/monitor", headers=h).json()
    assert after["replan"] is None  # nothing optional left to drop
    assert client.post(f"/goals/{goal_id}/replan/accept", headers=h,
                       json={"decision_id": offer["decision_id"]}).status_code == 409


def behind_for_a_week(client, make, h, monkeypatch):
    at(monkeypatch, DAY)
    goal_id, cur = mern(client, h)
    started_weeks_ago(make, goal_id, weeks=10, deadline_in_days=28)
    for i in range(7):
        at(monkeypatch, DAY + timedelta(days=i))
        out = client.get(f"/goals/{goal_id}/monitor", headers=h).json()
    return goal_id, cur, out["replan"]


def test_not_now_snoozes_the_offer_for_a_week(api, monkeypatch):
    client, make = api
    h = login(client)
    goal_id, _, offer = behind_for_a_week(client, make, h, monkeypatch)
    assert client.post(f"/goals/{goal_id}/replan/dismiss", headers=h,
                       json={"decision_id": offer["decision_id"]}).json() == {"dismissed": True}
    assert client.get(f"/goals/{goal_id}/monitor", headers=h).json()["replan"] is None
    at(monkeypatch, DAY + timedelta(days=6 + config.REPLAN_SNOOZE_DAYS + 1))
    assert client.get(f"/goals/{goal_id}/monitor", headers=h).json()["replan"] is not None


def test_a_stale_offer_is_refused_and_replaced(api, monkeypatch):
    client, make = api
    h = login(client)
    goal_id, cur, offer = behind_for_a_week(client, make, h, monkeypatch)
    client.post(f"/nodes/{node(cur, 'html_basics')['id']}/learn", headers=h)  # progress changed
    stale = client.post(f"/goals/{goal_id}/replan/accept", headers=h, json={"decision_id": offer["decision_id"]})
    assert stale.status_code == 409 and "changed" in stale.json()["detail"]
    fresh = client.get(f"/goals/{goal_id}/monitor", headers=h).json()["replan"]
    assert fresh["decision_id"] != offer["decision_id"]


def test_generated_pools_follow_the_new_version(api, monkeypatch):
    client, make = api
    h = login(client)
    goal_id, _, offer = behind_for_a_week(client, make, h, monkeypatch)
    with make() as s:  # pretend this roadmap was generated (curriculum-scoped pools)
        cur = s.scalar(select(Curriculum).where(Curriculum.goal_id == goal_id))
        cur.source = "gemini/m1"
        s.add(NodeQuestionPool(scope=f"cur:{cur.id}", node_key="js_basics", level="beginner", questions=[{"id": "q"}],
                               served_by="gemini", verified_by="groq"))
        s.commit()
    assert client.post(f"/goals/{goal_id}/replan/accept", headers=h,
                       json={"decision_id": offer["decision_id"]}).status_code == 200
    with make() as s:
        new = s.scalar(select(Curriculum).where(Curriculum.goal_id == goal_id, Curriculum.active.is_(True)))
        assert new.source == "gemini/m1" and s.get(NodeQuestionPool, (f"cur:{new.id}", "js_basics", "beginner"))


def test_ownership_and_track_goals(api, monkeypatch):
    client, make = api
    at(monkeypatch, DAY)
    h = login(client)
    goal_id, _ = mern(client, h)
    other = login(client, "Someone Else")
    assert client.get(f"/goals/{goal_id}/monitor", headers=other).status_code == 404
    assert client.post(f"/goals/{goal_id}/replan/accept", headers=other, json={"decision_id": 1}).status_code == 404
    assert client.post(f"/goals/{goal_id}/replan/accept", headers=h, json={"decision_id": 999}).status_code == 404
    track = client.post("/goals", headers=h, json={"cluster_id": "react", "deadline": "2027-03-01",
                                                   "weekly_hours": 6}).json()
    assert client.get(f"/goals/{track['goal']['id']}/monitor", headers=h).status_code == 404


def test_snapshots_events_and_struggle_after_failed_tests(api, monkeypatch):
    client, make = api
    at(monkeypatch, date.today())  # activity rows carry the real time: engagement counts days up to "today"
    h = login(client)
    goal_id, cur = mern(client, h)
    html = node(cur, "html_basics")
    client.post(f"/nodes/{html['id']}/learn", headers=h)
    for x in client.get(f"/nodes/{html['id']}/syllabus", headers=h).json()["lessons"]:
        client.post(f"/nodes/{html['id']}/lessons/{x['key']}/complete", headers=h, json={"minutes_spent": 120})
    for _ in range(2):  # first failure: retry with focus; second: a micro branch (refreshers)
        take(client, make, h, html["id"], "gate", wrong=lambda q: True)
    out = client.get(f"/goals/{goal_id}/monitor", headers=h).json()
    [top] = out["struggle"][:1]
    assert top["key"] == "html_basics" and top["struggling"] and top["score"] >= config.STRUGGLING
    assert out["engagement"] == round(1 / 7, 2)
    with make() as s:
        kinds = [x.kind for x in s.scalars(select(LearnerSignal).where(LearnerSignal.goal_id == goal_id))]
    assert kinds.count("pace") == 1 and "struggling" in kinds and kinds.count("coach") == 1
    assert out["coach"]["action"] == "add_review_day"


# --- coach note agent ---

NUMBERS = {"pace": {"ratio": 0.5, "status": "behind", "done_hours": 5, "planned_hours": 10, "behind_days": 2},
           "engagement": 0.29, "idle_days": 1, "struggle": [{"title": "Promises", "score": 0.7, "struggling": True}]}


def test_live_coach_note_is_one_call_a_day_and_never_names_the_learner(db, monkeypatch):
    goal = Goal(user_id=1, cluster_id="x", deadline=DAY, weekly_hours=5, kind="roadmap", goal_text="Ada's secret plan")
    db.add(goal)
    db.flush()
    calls = []

    def complete(system, user, schema, **kw):
        calls.append(system + user)
        kw["meta"].update(model="m1")
        return router.load_fixture("coach_note"), "groq"
    monkeypatch.setattr(llm, "complete_json", complete)
    first = monitor.coach(db, goal, NUMBERS, DAY, mode="live")
    assert first == {**router.load_fixture("coach_note"), "source": "groq"}
    assert monitor.coach(db, goal, NUMBERS, DAY, mode="live") == first and len(calls) == 1
    assert "Promises" in calls[0] and "Ada" not in calls[0] and "secret" not in calls[0]


@pytest.mark.parametrize("case", BAD_COACH, ids=[c["why"] for c in BAD_COACH])
def test_bad_coach_output_gives_the_template(db, monkeypatch, case):
    goal = Goal(user_id=1, cluster_id="x", deadline=DAY, weekly_hours=5, kind="roadmap")
    db.add(goal)
    db.flush()
    provider_replying(monkeypatch, lambda body: (200, case["output"]))
    note = monitor.coach(db, goal, NUMBERS, DAY, mode="live")
    assert note["source"] == "template" and note["action"] == "add_review_day"


def test_always_failing_provider_gives_the_template_and_logs_a_run(db, monkeypatch):
    goal = Goal(user_id=1, cluster_id="x", deadline=DAY, weekly_hours=5, kind="roadmap")
    db.add(goal)
    db.flush()
    provider_replying(monkeypatch, lambda body: (500, "down"))
    assert monitor.coach(db, goal, NUMBERS, DAY, mode="live")["source"] == "template"
    assert [(r.task, r.agent) for r in db.scalars(select(AgentRun))] == [("coach_note", "monitor")]


@pytest.mark.parametrize("numbers,action", [
    ({**NUMBERS, "pace": {**NUMBERS["pace"], "behind_days": 7}}, "drop_optional"),
    ({**NUMBERS, "struggle": []}, "compress"),
    ({**NUMBERS, "struggle": [], "pace": {**NUMBERS["pace"], "status": "ahead"}}, "none"),
    ({**NUMBERS, "struggle": [], "idle_days": 5, "pace": {**NUMBERS["pace"], "status": "on_track"}}, "none"),
])
def test_template_actions(numbers, action):
    assert monitor.template_note(numbers)["action"] == action


# --- re-plan agent ---

def test_live_replan_proposal_is_validated_or_falls_back(monkeypatch):
    from test_monitor_rules import TOPS
    statuses = {"a": "passed"}

    def reply(data):
        def complete(system, user, schema, **kw):
            kw["meta"].update(model="m1")
            return data, "gemini"
        monkeypatch.setattr(llm, "complete_json", complete)
    reply({"order": ["b", "d", "cap"], "drop": ["c"], "rationale": "C is optional."})
    res = replanner.propose(TOPS, statuses, 2, 4, 10, "Dev", mode="live")
    assert res.source == "gemini" and res.data["summary"]["dropped"] == ["C"]
    reply({"order": ["b", "cap"], "drop": ["d"]})  # tries to drop a must-have
    assert replanner.propose(TOPS, statuses, 2, 4, 10, "Dev", mode="live").source == "heuristic"
