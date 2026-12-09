"""M8a acceptance: a failed topic test goes through the Path Controller (FULL_SPEC section 6, demos D and E).
Mock mode unless stated."""
import re

from sqlalchemy import select

from app import branch_flow, config, llm
from app.agents import path_controller
from app.models import AgentRun, Decision, Goal, NodeAttempt, RemedialItem
from test_lessons_api import lesson_llm
from test_nodes_api import answers, build, node, study, take
from test_roadmap import login


def everything_wrong(q):
    return True


def skip(client, make, h, node_id):
    _, res = take(client, make, h, node_id, "diagnostic")
    assert res["outcome"] == "skipped"


def fail_gate(client, make, h, node_id, wrong=everything_wrong):
    client.post(f"/nodes/{node_id}/learn", headers=h)
    study(client, h, node_id)
    return take(client, make, h, node_id, "gate", wrong=wrong)


def pass_item(client, make, h, item_id):
    assert client.post(f"/remedial/{item_id}/test/start", headers=h).status_code == 409  # read the refresher first
    assert client.post(f"/remedial/{item_id}/lesson/complete", headers=h).json()["can_test"]
    started = client.post(f"/remedial/{item_id}/test/start", headers=h).json()
    assert 3 <= len(started["questions"]) <= config.BRANCH_TEST_SIZE
    assert all("correct_index" not in q and "explanation" not in q for q in started["questions"])
    res = client.post(f"/remedial/{item_id}/test/submit", headers=h,
                      json={"attempt_id": started["attempt_id"], "answers": answers(make, started["attempt_id"])})
    assert res.status_code == 200, res.text
    return res.json()


def test_demo_d_weak_prereq_branches_and_merges_back(api):
    client, make = api
    h = login(client)
    goal_id, cur = build(client, h)
    html, css = node(cur, "html_basics"), node(cur, "css_basics")
    skip(client, make, h, html["id"])
    _, res = fail_gate(client, make, h, css["id"])
    assert res["outcome"] == "open" and res["action"] == "branch_prereq"
    [item] = res["branch"]
    assert (item["ref"], item["kind"], item["title"]) == ("node:html_basics", "prereq", html["title"])
    assert res["learner_note"]

    detail = client.get(f"/nodes/{css['id']}", headers=h).json()
    assert detail["status"] == "paused" and not detail["can_gate"] and detail["paused_on"][0]["id"] == item["id"]
    assert client.post(f"/nodes/{css['id']}/gate/start", headers=h).status_code == 409
    assert client.get(f"/nodes/{css['id']}/syllabus", headers=h).json()["status"] == "ready"  # lessons stay readable
    roadmap = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
    assert node(roadmap, "css_basics")["paused_on"][0]["ref"] == "node:html_basics" and roadmap["reviews"] == []

    got = client.get(f"/remedial/{item['id']}", headers=h).json()
    assert got["lesson"]["status"] == "ready" and got["lesson"]["grounded"] is False and not got["can_test"]
    assert got["parents"] == [{"id": css["id"], "key": "css_basics", "title": css["title"]}]
    done = pass_item(client, make, h, item["id"])
    assert done["passed"] and done["merged"] == [{"id": css["id"], "key": "css_basics", "title": css["title"]}]
    detail = client.get(f"/nodes/{css['id']}", headers=h).json()
    assert detail["status"] == "open" and detail["can_gate"] and detail["paused_on"] == []
    _, retry = take(client, make, h, css["id"], "gate")
    assert retry["passed"] and retry["action"] == "advance"
    with make() as s:
        kinds = [d.kind for d in s.scalars(select(Decision).order_by(Decision.id))]
    assert kinds == ["branch_prereq", "merge"]


def test_demo_e_two_topics_share_one_branch(api):
    client, make = api
    h = login(client)
    _, cur = build(client, h)
    for key in ("js_basics", "js_functions", "js_async"):
        skip(client, make, h, node(cur, key)["id"])
    fetch, nodejs = node(cur, "js_fetch"), node(cur, "node_basics")
    _, first = fail_gate(client, make, h, fetch["id"])
    _, second = fail_gate(client, make, h, nodejs["id"])
    assert first["branch"][0]["ref"] == second["branch"][0]["ref"] == "node:js_async"
    assert first["branch"][0]["id"] == second["branch"][0]["id"]  # one shared item
    item = client.get(f"/remedial/{first['branch'][0]['id']}", headers=h).json()
    assert {p["key"] for p in item["parents"]} == {"js_fetch", "node_basics"}
    done = pass_item(client, make, h, item["id"])
    assert {m["key"] for m in done["merged"]} == {"js_fetch", "node_basics"}
    for n in (fetch, nodejs):
        assert client.get(f"/nodes/{n['id']}", headers=h).json()["status"] == "open"


def test_first_failure_retries_then_a_repeat_opens_a_micro_branch(api):
    client, make = api
    h = login(client)
    _, cur = build(client, h)
    html = node(cur, "html_basics")  # no prerequisites, no earlier topics: no review question
    _, first = fail_gate(client, make, h, html["id"])
    assert first["action"] == "retry_with_focus" and first["branch"] == []
    study(client, h, html["id"])
    _, second = take(client, make, h, html["id"], "gate", wrong=everything_wrong)
    assert second["action"] == "branch_micro"
    assert 1 <= len(second["branch"]) <= config.MAX_BRANCH_ITEMS
    assert all(i["ref"].startswith("sub:html_basics:") and i["kind"] == "subtopic" for i in second["branch"])
    assert client.get(f"/nodes/{html['id']}", headers=h).json()["status"] == "paused"

    # prune: refreshing the whole topic another way covers its subtopic items, so the topic merges back
    with make() as s:
        goal = s.get(Goal, s.get(RemedialItem, second["branch"][0]["id"]).goal_id)
        pruned, merged = branch_flow.settle(s, goal, passed_refs=["node:html_basics"])
        s.commit()
    assert len(pruned) == len(second["branch"]) and [m["key"] for m in merged] == ["html_basics"]
    detail = client.get(f"/nodes/{html['id']}", headers=h).json()
    assert detail["status"] == "open" and detail["weak_subtopics"][0]["key"] == second["branch"][0]["ref"][-2:]


def test_a_skipped_topic_with_a_wrong_review_reopens_as_a_review_item(api):
    client, make = api
    h = login(client)
    goal_id, cur = build(client, h)
    html, css = node(cur, "html_basics"), node(cur, "css_basics")
    skip(client, make, h, html["id"])
    _, res = fail_gate(client, make, h, css["id"], wrong=lambda q: bool(q.get("review")))
    assert res["passed"] and res["action"] == "advance"
    [review] = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()["reviews"]
    assert (review["ref"], review["kind"]) == ("node:html_basics", "review")
    assert client.get(f"/nodes/{html['id']}", headers=h).json()["status"] == "skipped"  # nothing reopened in full
    assert pass_item(client, make, h, review["id"])["passed"]
    assert client.get(f"/goals/{goal_id}/curriculum", headers=h).json()["reviews"] == []


def test_item_errors_and_ownership(api):
    client, make = api
    h = login(client)
    _, cur = build(client, h)
    skip(client, make, h, node(cur, "html_basics")["id"])
    _, res = fail_gate(client, make, h, node(cur, "css_basics")["id"])
    item_id = res["branch"][0]["id"]
    other = login(client, "Someone Else")
    assert client.get(f"/remedial/{item_id}", headers=other).status_code == 404
    assert client.post(f"/remedial/{item_id}/lesson/complete", headers=other).status_code == 404
    assert client.get("/remedial/999999", headers=h).status_code == 404
    client.post(f"/remedial/{item_id}/lesson/complete", headers=h)
    started = client.post(f"/remedial/{item_id}/test/start", headers=h).json()
    newer = client.post(f"/remedial/{item_id}/test/start", headers=h).json()
    assert client.post(f"/remedial/{item_id}/test/submit", headers=h,
                       json={"attempt_id": started["attempt_id"], "answers": {}}).status_code == 409
    failed = client.post(f"/remedial/{item_id}/test/submit", headers=h,
                         json={"attempt_id": newer["attempt_id"], "answers": {}}).json()
    assert not failed["passed"] and failed["merged"] == []
    assert client.get(f"/nodes/{node(cur, 'css_basics')['id']}", headers=h).json()["status"] == "paused"


def test_struggling_is_recorded_after_repeated_item_failures(api):
    client, make = api
    h = login(client)
    _, cur = build(client, h)
    skip(client, make, h, node(cur, "html_basics")["id"])
    _, res = fail_gate(client, make, h, node(cur, "css_basics")["id"])
    item_id = res["branch"][0]["id"]
    client.post(f"/remedial/{item_id}/lesson/complete", headers=h)
    for _ in range(config.BRANCH_STRUGGLE_TRIES):
        started = client.post(f"/remedial/{item_id}/test/start", headers=h).json()
        client.post(f"/remedial/{item_id}/test/submit", headers=h, json={"attempt_id": started["attempt_id"],
                                                                         "answers": {}})
    with make() as s:
        assert [d.kind for d in s.scalars(select(Decision))].count("struggling") == 1


def root_cause_llm(monkeypatch, sent):
    """lesson_llm + a root cause that picks the first candidate and adds one new micro-concept."""
    lesson_llm(monkeypatch, sent)
    base = llm.complete_json

    def complete(system, user, schema, **kw):
        if schema is path_controller.RootCauses:
            sent.append(user)
            kw["meta"].update(model="m1")
            first = re.search(r"^- (node:[a-z0-9_]+):", user, re.M).group(1)
            return {"root_causes": [{"ref": "new:measuring_basics", "title": "Measuring basics", "why": "units"},
                                    {"ref": first, "why": "the earlier topic"}],
                    "branch_order": ["new:measuring_basics", first], "learner_note": "Nearly there."}, "groq"
        return base(system, user, schema, **kw)

    monkeypatch.setattr(llm, "complete_json", complete)


def test_live_root_cause_adds_a_new_micro_concept_with_its_own_questions(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    sent = []
    root_cause_llm(monkeypatch, sent)
    h = login(client, "Zelda Quartermain")
    goal_id, cur = build(client, h, "become a pastry chef")
    first = next(n for n in cur["nodes"] if n["status"] == "pending_diagnostic")
    skip(client, make, h, first["id"])
    cur = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
    nxt = next(n for n in cur["nodes"] if n["status"] == "pending_diagnostic" and first["key"] in n["prereqs"])
    _, res = fail_gate(client, make, h, nxt["id"])
    assert res["action"] == "branch_prereq" and res["learner_note"] == "Nearly there."
    assert [i["ref"] for i in res["branch"]] == ["new:measuring_basics", f"node:{first['key']}"]
    new_id = res["branch"][0]["id"]
    prep = client.get(f"/remedial/{new_id}", headers=h).json()
    assert prep["lesson"]["status"] == "preparing"  # built in a job after the response
    got = client.get(f"/remedial/{new_id}", headers=h).json()
    # the fake lesson cites a source although no pages were found: rejected, so the template is served
    assert got["lesson"]["status"] == "ready" and got["lesson"]["served_by"] == "template"
    assert not got["lesson"]["grounded"] and got["lesson"]["lesson"]["title"] == "Refresher: Measuring basics"
    client.post(f"/remedial/{new_id}/lesson/complete", headers=h)
    started = client.post(f"/remedial/{new_id}/test/start", headers=h).json()
    assert started["questions"] and all("Generated question" in q["question"] for q in started["questions"])
    with make() as s:
        assert s.scalar(select(Decision).where(Decision.kind == "branch_prereq")).source == "groq"
        assert "root_cause" in {r.task for r in s.scalars(select(AgentRun))}
        assert s.scalar(select(NodeAttempt).where(NodeAttempt.kind == "branch")).remedial_item_id == new_id
    assert not any("Zelda" in p or "pastry" in p.lower() for p in sent if "Candidate concepts" in p)
