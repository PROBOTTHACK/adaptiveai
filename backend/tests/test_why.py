"""M9a: the "Why?" drawer (GET /goals/{id}/decisions) explains topics from decisions + submitted tests."""
import json

from conftest import api_goal
from test_branches_api import fail_gate, pass_item, skip
from test_nodes_api import build, node
from test_roadmap import login


def why(client, h, goal_id, node_id=None):
    r = client.get(f"/goals/{goal_id}/decisions", headers=h, params={"node": node_id} if node_id else {})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_failed_topic_explains_its_refresher_and_merge(api):
    client, make = api
    h = login(client)
    goal_id, cur = build(client, h)
    html, css = node(cur, "html_basics"), node(cur, "css_basics")
    skip(client, make, h, html["id"])
    _, res = fail_gate(client, make, h, css["id"])
    item = res["branch"][0]

    entries = why(client, h, goal_id, css["id"])
    assert sorted(e["kind"] for e in entries) == ["branch_prereq", "test_gate"]
    branch = next(e for e in entries if e["kind"] == "branch_prereq")
    assert branch["title"] == "Opened refreshers on earlier topics" and branch["rule"]
    assert branch["inputs"]["refreshers"] == [html["title"]] and branch["source"] and branch["rationale"]
    gate = next(e for e in entries if e["kind"] == "test_gate")
    assert "not passed" in gate["title"] and "%" in gate["rule"] and gate["ai"] is False

    pass_item(client, make, h, item["id"])
    entries = why(client, h, goal_id, css["id"])
    assert entries[0]["kind"] == "merge" and entries[0]["title"] == "Back to the topic"
    assert {"branch_prereq", "test_gate", "merge"} <= {e["kind"] for e in entries}
    text = json.dumps(entries)
    assert "correct_index" not in text and "explanation" not in text and "options" not in text

    all_goal = why(client, h, goal_id)  # without a topic: the goal's decisions, newest first
    assert [e["kind"] for e in all_goal] == ["merge", "branch_prereq"]


def test_a_diagnostic_explains_skipped_vs_open(api):
    client, make = api
    h = login(client)
    goal_id, cur = build(client, h)
    html = node(cur, "html_basics")
    skip(client, make, h, html["id"])
    [entry] = why(client, h, goal_id, html["id"])
    assert entry["kind"] == "test_diagnostic" and entry["title"].endswith("-> skipped")
    assert "Test out at 75%" in entry["rule"] and entry["inputs"]["score"] == 100


def test_owner_checks_and_track_goals(api):
    client, _ = api
    h = login(client)
    goal_id, cur = build(client, h)
    other = login(client, "bob")
    assert client.get(f"/goals/{goal_id}/decisions", headers=other).status_code == 404
    assert client.get("/goals/999999/decisions", headers=h).status_code == 404
    assert client.get(f"/goals/{goal_id}/decisions", headers=h, params={"node": 999999}).status_code == 404
    th, track_id, _ = api_goal(client, "react", ())
    assert client.get(f"/goals/{track_id}/decisions", headers=th).json() == []
