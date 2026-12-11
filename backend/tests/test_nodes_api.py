"""M6 acceptance: roadmap topics are playable. Diagnostic pass skips a topic, failing opens it, a passed gate unlocks
the next topic (FULL_SPEC section 13). Mock mode unless stated."""
import re

from sqlalchemy import select

from app import config, llm
from app.agents import assessment
from app.models import AgentRun, NodeAttempt, NodeQuestionPool, NodeState
from test_roadmap import fake_llm, login, roadmap

MERN = "MERN full stack developer in 4 months"


def build(client, h, text=MERN):
    goal_id = roadmap(client, h, text=text).json()["goal"]["id"]
    return goal_id, client.get(f"/goals/{goal_id}/curriculum", headers=h).json()


def node(cur, key):
    return next(n for n in cur["nodes"] if n["key"] == key)


def answers(make, attempt_id, wrong=lambda q: False):
    """Correct answers (read server-side), except where `wrong(question)` is true."""
    with make() as s:
        qs = s.get(NodeAttempt, attempt_id).questions
    return {q["id"]: (q["correct_index"] + 1) % 4 if wrong(q) else q["correct_index"] for q in qs}


def study(client, h, node_id, share=1.0):
    """Complete the first `share` of the topic's listed lessons (M7: the topic test opens at 80%)."""
    lessons = client.get(f"/nodes/{node_id}/syllabus", headers=h).json()["lessons"]
    for x in lessons[: round(len(lessons) * share)]:
        assert client.post(f"/nodes/{node_id}/lessons/{x['key']}/complete", headers=h,
                           json={"minutes_spent": 20}).status_code == 200
    return lessons


def take(client, make, h, node_id, kind, wrong=lambda q: False):
    started = client.post(f"/nodes/{node_id}/{kind}/start", headers=h)
    assert started.status_code == 200, started.text
    body = started.json()
    res = client.post(f"/nodes/{node_id}/{kind}/submit", headers=h,
                      json={"attempt_id": body["attempt_id"], "answers": answers(make, body["attempt_id"], wrong)})
    assert res.status_code == 200, res.text
    return body, res.json()


def test_acceptance_skip_open_gate_unlock(api):
    client, make = api
    h = login(client)
    goal_id, cur = build(client, h)
    assert cur["progress"] == {"done": 0, "total": len(cur["nodes"]), "complete": False}
    html = node(cur, "html_basics")
    assert html["status"] == "pending_diagnostic" and node(cur, "css_basics")["status"] == "locked"

    started, res = take(client, make, h, html["id"], "diagnostic")
    assert 6 <= len(started["questions"]) <= 8
    assert all("correct_index" not in q and "explanation" not in q for q in started["questions"])
    assert {q["subtopic"] for q in started["questions"]} == {"Document structure", "Semantic elements", "Forms"}
    assert (res["outcome"], res["passed"]) == ("skipped", True) and "css_basics" in res["unlocked"]
    assert all("explanation" in q for q in res["per_question"])  # answers only after submitting

    css = node(client.get(f"/goals/{goal_id}/curriculum", headers=h).json(), "css_basics")
    _, res = take(client, make, h, css["id"], "diagnostic", wrong=lambda q: True)
    assert res["outcome"] == "open" and len(res["weak_subtopics"]) == 3 and res["unlocked"] == []
    detail = client.get(f"/nodes/{css['id']}", headers=h).json()
    assert detail["status"] == "open" and not detail["can_gate"] and not detail["can_diagnose"]
    assert client.post(f"/nodes/{css['id']}/diagnostic/start", headers=h).status_code == 409
    assert client.post(f"/nodes/{css['id']}/gate/start", headers=h).status_code == 409  # lessons first
    study(client, h, css["id"])
    assert client.get(f"/nodes/{css['id']}", headers=h).json()["can_gate"]

    gate, res = take(client, make, h, css["id"], "gate")
    reviews = [q for q in gate["questions"] if q["review"]]
    assert len(gate["questions"]) == 6 and len(reviews) == 1 and reviews[0]["subtopic"] == "Review"
    assert res["outcome"] == "passed" and res["review"] == {"node_key": "html_basics", "correct": True}
    cur = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
    assert node(cur, "css_basics")["status"] == "passed" and cur["progress"]["done"] == 2
    assert node(cur, "js_basics")["status"] == "pending_diagnostic"  # html + css done -> next topic opens


def test_partial_skip_keeps_only_weak_subtopics_and_a_failed_gate_retries(api):
    client, make = api
    h = login(client)
    _, cur = build(client, h)
    html = node(cur, "html_basics")
    _, res = take(client, make, h, html["id"], "diagnostic", wrong=lambda q: q["subtopic"] == "s1")
    assert res["outcome"] == "partial" and [w["title"] for w in res["weak_subtopics"]] == ["Semantic elements"]
    detail = client.get(f"/nodes/{html['id']}", headers=h).json()
    assert detail["status"] == "partial" and detail["weak_subtopics"] == [{"key": "s1", "title": "Semantic elements"}]
    lessons = study(client, h, html["id"])
    assert {x["subtopic"] for x in lessons} <= {"s1", None}  # only the weak subtopic's lessons + topic-wide ones
    gate, res = take(client, make, h, html["id"], "gate", wrong=lambda q: True)
    assert res["outcome"] == "partial" and not res["passed"] and res["unlocked"] == []
    # the failed test made more subtopics weak: their lessons are listed now and must be done before a retry
    assert client.post(f"/nodes/{html['id']}/gate/start", headers=h).status_code == 409
    assert len(study(client, h, html["id"])) > len(lessons)
    retry = client.post(f"/nodes/{html['id']}/gate/start", headers=h).json()
    assert retry["attempt_id"] != gate["attempt_id"]


def test_attempt_rules_and_ownership(api):
    client, make = api
    h = login(client)
    _, cur = build(client, h)
    html = node(cur, "html_basics")
    first = client.post(f"/nodes/{html['id']}/diagnostic/start", headers=h).json()
    second = client.post(f"/nodes/{html['id']}/diagnostic/start", headers=h).json()
    stale = client.post(f"/nodes/{html['id']}/diagnostic/submit", headers=h,
                        json={"attempt_id": first["attempt_id"], "answers": {}})
    assert stale.status_code == 409
    ok = client.post(f"/nodes/{html['id']}/diagnostic/submit", headers=h,
                     json={"attempt_id": second["attempt_id"], "answers": answers(make, second["attempt_id"])})
    assert ok.status_code == 200
    again = client.post(f"/nodes/{html['id']}/diagnostic/submit", headers=h,
                        json={"attempt_id": second["attempt_id"], "answers": {}})
    assert again.status_code == 409
    assert client.post(f"/nodes/{html['id']}/gate/start", headers=h).status_code == 409  # skipped: no gate
    assert client.post(f"/nodes/{node(cur, 'react_hooks')['id']}/diagnostic/start", headers=h).status_code == 409
    assert client.post(f"/nodes/{html['id']}/diagnostic/submit", headers=h,
                       json={"attempt_id": 999, "answers": {}}).status_code == 404
    eve = login(client, "eve")
    assert client.get(f"/nodes/{html['id']}", headers=eve).status_code == 404
    assert client.post(f"/nodes/{html['id']}/diagnostic/start", headers=eve).status_code == 404
    assert client.post(f"/nodes/{html['id']}/bogus/start", headers=h).status_code == 404


def test_start_learning_without_a_diagnostic(api):
    client, _ = api
    h = login(client)
    _, cur = build(client, h)
    html = node(cur, "html_basics")
    opened = client.post(f"/nodes/{html['id']}/learn", headers=h).json()
    assert opened["status"] == "open" and not opened["can_gate"]
    assert opened["lessons"]["done"] == 0 and opened["lessons"]["gate_at"] >= 1
    assert client.post(f"/nodes/{html['id']}/learn", headers=h).status_code == 409


def test_projects_are_marked_done_and_finish_the_roadmap(api):
    client, make = api
    h = login(client)
    goal_id, cur = build(client, h)
    cap = next(n for n in cur["nodes"] if n["kind"] == "project")
    assert client.post(f"/nodes/{cap['id']}/complete", headers=h).status_code == 409  # still locked
    assert client.post(f"/nodes/{cap['id']}/diagnostic/start", headers=h).status_code == 409
    with make() as s:
        for row in s.scalars(select(NodeState).where(NodeState.goal_id == goal_id)):
            row.status = "open" if row.node_id == cap["id"] else "passed"
        s.commit()
    done = client.post(f"/nodes/{cap['id']}/complete", headers=h).json()
    assert done["goal_complete"] and done["node"]["status"] == "passed"
    assert client.get(f"/goals/{goal_id}/curriculum", headers=h).json()["progress"]["complete"]


def test_ai_engineer_is_playable_offline_and_others_get_labelled_placeholders(api):
    client, make = api
    h = login(client)
    _, ai = build(client, h, "AI Engineer in 12 weeks")
    first = next(n for n in ai["nodes"] if n["status"] == "pending_diagnostic")
    _, res = take(client, make, h, first["id"], "diagnostic")
    assert res["outcome"] == "skipped"
    _, da = build(client, h, "data analyst in 12 weeks")
    first = next(n for n in da["nodes"] if n["status"] == "pending_diagnostic")
    detail = client.get(f"/nodes/{first['id']}", headers=h).json()
    assert detail["has_questions"] and detail["placeholder"] and not detail["needs_live"]
    started = client.post(f"/nodes/{first['id']}/diagnostic/start", headers=h).json()
    assert started["placeholder"] and started["questions"]
    assert all("correct_index" not in q and "explanation" not in q for q in started["questions"])


def test_track_goals_have_no_topic_states(api):
    client, _ = api
    h = login(client)
    body = client.post("/goals", headers=h, json={"cluster_id": "react", "deadline": "2027-06-01",
                                                  "weekly_hours": 5}).json()
    cur = client.get(f"/goals/{body['goal']['id']}/curriculum", headers=h).json()
    assert cur["progress"] is None and all(n["status"] is None for n in cur["nodes"])
    assert client.get(f"/nodes/{cur['nodes'][0]['id']}", headers=h).status_code == 404


# --- live: questions are generated + verified in background jobs ---

def live_llm(monkeypatch, sent, fail_questions=False):
    """Curriculum fixtures; node questions cover however many subtopics the prompt lists; verify agrees."""
    fake_llm(monkeypatch, sent=sent)
    roadmap_fake = llm.complete_json

    def complete(system, user, schema, **kw):
        if schema is assessment.NodeQuestionSet:
            sent.append(user)
            if fail_questions:
                raise RuntimeError("provider down")
            kw["meta"].update(model="m1")
            n = len(re.findall(r"^\d+\. ", user, re.M))
            qs = [{"subtopic": i % n + 1, "question": f"Generated question number {i}?",
                   "options": [f"right {i}", f"w{i}a", f"w{i}b", f"w{i}c"], "correct_index": 0,
                   "explanation": "e"} for i in range(max(8, n))]
            return {"questions": qs}, kw["providers"][0]["name"]
        if schema is assessment.BlindAnswers:
            kw["meta"].update(model="m1")
            return {"answers": [0] * len(re.findall(r"^Q\d+\.", user, re.M))}, kw["providers"][0]["name"]
        return roadmap_fake(system, user, schema, **kw)

    monkeypatch.setattr(llm, "complete_json", complete)


def test_live_first_topics_get_verified_pools_after_the_build(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    sent = []
    live_llm(monkeypatch, sent)
    h = login(client, "Zelda Quartermain")
    goal_id, cur = build(client, h, "become a pastry chef")  # no template: the LLM plan, no bank
    first = next(n for n in cur["nodes"] if n["status"] == "pending_diagnostic")
    started = client.post(f"/nodes/{first['id']}/diagnostic/start", headers=h).json()
    assert started["questions"] and all("Generated question" in q["question"] for q in started["questions"])
    with make() as s:
        pools = list(s.scalars(select(NodeQuestionPool)))
        runs = [(r.task, r.provider) for r in s.scalars(select(AgentRun).where(AgentRun.task.like("node_%")))]
    assert pools and all(p.scope.startswith("cur:") for p in pools)
    assert ("node_questions", "groq") in runs and ("node_verify", "gemini") in runs
    assert not any("Zelda" in prompt for prompt in sent)


def test_live_missing_pool_shows_preparing_then_works(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    sent = []
    live_llm(monkeypatch, sent, fail_questions=True)
    h = login(client)
    goal_id, cur = build(client, h, "become a pastry chef")
    first = next(n for n in cur["nodes"] if n["status"] == "pending_diagnostic")
    live_llm(monkeypatch, sent)  # the provider is back
    prep = client.post(f"/nodes/{first['id']}/diagnostic/start", headers=h).json()
    assert prep["status"] == "preparing" and prep["job_id"]
    assert client.get(f"/jobs/{prep['job_id']}", headers=h).json()["status"] == "done"  # ran after the response
    assert client.post(f"/nodes/{first['id']}/diagnostic/start", headers=h).json()["questions"]


def _pending(client, h, goal_id, skip=()):
    cur = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
    return next(n for n in cur["nodes"] if n["status"] == "pending_diagnostic" and n["kind"] != "project"
                and n["key"] not in skip)


def test_three_topics_tested_out_in_a_row_make_the_next_diagnostic_hard(api):
    """M10a (FULL_SPEC 3): after 3 skips in a row the next diagnostic draws the topic's hard questions first."""
    client, make = api
    h = login(client)
    goal_id, _ = build(client, h)
    for _ in range(2):
        n = _pending(client, h, goal_id)
        assert not client.get(f"/nodes/{n['id']}", headers=h).json()["hard_next"]
        started, res = take(client, make, h, n["id"], "diagnostic")
        assert res["outcome"] == "skipped" and not started["hard"]
    n = _pending(client, h, goal_id)
    _, res = take(client, make, h, n["id"], "diagnostic")
    assert res["outcome"] == "skipped"

    n = _pending(client, h, goal_id)
    detail = client.get(f"/nodes/{n['id']}", headers=h).json()
    assert detail["hard_next"]
    for _ in range(2):  # a restarted diagnostic is hard again but logs one decision
        started = client.post(f"/nodes/{n['id']}/diagnostic/start", headers=h).json()
        assert started["hard"] and "3 topics in a row" in started["hard_note"]
    with make() as s:
        qs = s.get(NodeAttempt, started["attempt_id"]).questions
    assert sum(q.get("difficulty") == "hard" for q in qs) == 2  # both hard bank questions are in
    why = client.get(f"/goals/{goal_id}/decisions", params={"node": n["id"]}, headers=h).json()
    hard = [e for e in why if e["kind"] == "hard_pool"]
    assert len(hard) == 1 and hard[0]["title"] == "Harder diagnostic" and "2 hard questions" in hard[0]["rationale"]

    # a diagnostic that doesn't test out resets the streak
    res = client.post(f"/nodes/{n['id']}/diagnostic/submit", headers=h, json={
        "attempt_id": started["attempt_id"], "answers": answers(make, started["attempt_id"], wrong=lambda q: True)})
    assert res.json()["outcome"] == "open"
    n2 = _pending(client, h, goal_id)
    assert not client.get(f"/nodes/{n2['id']}", headers=h).json()["hard_next"]
    assert not client.post(f"/nodes/{n2['id']}/diagnostic/start", headers=h).json()["hard"]
