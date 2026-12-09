"""M8c: a roadmap with no hand-written questions behaves like MERN end to end in mock mode (placeholder questions):
diagnostic -> learn -> gate fail on a weak prerequisite -> AI/heuristic branch -> refresher -> merge -> gate pass ->
every must-have done -> certificate. And `GET /goals/{id}/path` serves it in the MERN path shape with its own graph."""
from sqlalchemy import select

from app.models import Certificate, Goal
from test_branches_api import fail_gate, pass_item, skip
from test_nodes_api import build, node, take
from test_roadmap import login

ANALYST = "data analyst in 12 weeks"  # template without a question bank


def path(client, h, goal_id):
    r = client.get(f"/goals/{goal_id}/path", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def item(p, key):
    return next(i for i in p["items"] if i["concept_id"] == key)


def finish_everything(client, make, h, goal_id):
    """Test out of every topic as it unlocks and mark projects done, until nothing is left to do."""
    last = None
    for _ in range(40):
        cur = client.get(f"/goals/{goal_id}/curriculum", headers=h).json()
        todo = [n for n in cur["nodes"] if n["status"] in ("pending_diagnostic", "open")]
        if not todo:
            return last
        n = todo[0]
        if n["kind"] == "project":
            if n["status"] == "pending_diagnostic":
                client.post(f"/nodes/{n['id']}/learn", headers=h)
            last = client.post(f"/nodes/{n['id']}/complete", headers=h).json()
        elif n["status"] == "pending_diagnostic":
            _, last = take(client, make, h, n["id"], "diagnostic")
        else:
            _, last = take(client, make, h, n["id"], "gate")
    raise AssertionError("roadmap did not finish")


def test_full_loop_with_placeholder_questions_ends_with_a_certificate(api):
    client, make = api
    h = login(client)
    goal_id, cur = build(client, h, ANALYST)
    basics, analytics = node(cur, "sql_basics"), node(cur, "sql_analytics")
    skip(client, make, h, basics["id"])
    _, res = fail_gate(client, make, h, analytics["id"])
    assert res["action"] == "branch_prereq" and res["branch"][0]["ref"] == "node:sql_basics"

    p = path(client, h, goal_id)
    it = item(p, "sql_analytics")
    assert it["status"] == "paused" and it["branches"][0]["status"] == "active"
    [refresher] = it["branches"][0]["items"]
    assert (refresher["concept_id"], refresher["status"], refresher["remedial_id"]) == ("sql_basics", "available",
                                                                                       res["branch"][0]["id"])
    assert p["active_branches"][0]["parent_item_id"] == analytics["id"]

    done = pass_item(client, make, h, refresher["remedial_id"])
    assert done["merged"][0]["key"] == "sql_analytics"
    it = item(path(client, h, goal_id), "sql_analytics")
    assert it["status"] == "in_progress" and it["branches"][0]["status"] == "resolved"
    _, retry = take(client, make, h, analytics["id"], "gate")
    assert retry["passed"] and retry["new_certificates"] == []

    final = finish_everything(client, make, h, goal_id)
    assert final["goal_complete"] and len(final["new_certificates"]) == 1
    cert = final["new_certificates"][0]
    assert cert["cluster_name"] == "Data Analyst" and cert["goal_id"] == goal_id
    p = path(client, h, goal_id)
    assert p["complete"] and p["goal"]["status"] == "completed"
    assert [c["public_id"] for c in p["certificates"]] == [cert["public_id"]]
    verified = client.get(f"/verify/{cert['public_id']}").json()
    assert verified["valid"] and verified["cluster_name"] == "Data Analyst"
    pdf = client.get(f"/certificates/{cert['public_id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    goal2, _ = build(client, h, "data analyst in 20 weeks")  # same role again: no second certificate
    assert finish_everything(client, make, h, goal2)["new_certificates"] == []
    with make() as s:
        assert len(list(s.scalars(select(Certificate)))) == 1
        assert s.get(Goal, goal2).status == "completed"


def test_roadmap_path_has_the_track_shape_and_its_own_graph(api):
    client, make = api
    h = login(client)
    goal_id, cur = build(client, h, ANALYST)
    p = path(client, h, goal_id)
    assert set(p) >= {"goal", "pacing", "items", "active_branches", "certificates", "mastery", "graph"}
    assert [i["concept_id"] for i in p["items"]] == p["graph"]["targets"] == [n["key"] for n in cur["nodes"]]
    concept = next(c for c in p["graph"]["concepts"] if c["id"] == "sql_analytics")
    assert concept["prereqs"] == ["sql_basics"] and concept["name"] == node(cur, "sql_analytics")["title"]
    assert {i["status"] for i in p["items"]} <= {"available", "locked"}
    assert p["pacing"]["hours_needed"] > 0 and p["pacing"]["progress_pct"] == 0
    skip(client, make, h, node(cur, "sql_basics")["id"])
    p = path(client, h, goal_id)
    assert item(p, "sql_basics")["status"] == "passed" and item(p, "sql_basics")["skipped"]
    assert p["mastery"]["sql_basics"]["mastered"] and item(p, "sql_analytics")["status"] == "available"
    assert "correct_index" not in str(p)


def test_track_path_carries_its_graph_and_building_roadmaps_wait(api, monkeypatch):
    client, _ = api
    h = login(client)
    body = client.post("/goals", headers=h, json={"cluster_id": "react", "deadline": "2027-06-01",
                                                  "weekly_hours": 5}).json()
    p = client.get(f"/goals/{body['goal']['id']}/path", headers=h).json()
    assert p["graph"]["targets"] and all({"id", "name", "prereqs"} <= set(c) for c in p["graph"]["concepts"])
    with _make_building(api, h) as goal_id:
        assert client.get(f"/goals/{goal_id}/path", headers=h).status_code == 409


class _make_building:
    def __init__(self, api, h):
        self.client, self.make = api
        self.h = h

    def __enter__(self):
        goal_id, _ = build(self.client, self.h, ANALYST)
        with self.make() as s:
            s.get(Goal, goal_id).curriculum_status = "building"
            s.commit()
        return goal_id

    def __exit__(self, *exc):
        return False
