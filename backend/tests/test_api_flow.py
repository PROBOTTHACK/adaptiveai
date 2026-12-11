"""End-to-end API flow in mock mode (acceptance A-D)."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db, init_db
from conftest import sign_in
from app.engine import graph
from app.main import app

KNOWN = {"js_basics", "js_functions", "js_async", "js_fetch", "html_basics"}
ANSWERS = {q["id"]: q["correct_index"] for qs in graph.question_bank().values() for q in qs}


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    init_db(engine)
    make = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with make() as s:
            yield s

    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


def login(client, name="ada") -> dict:
    return sign_in(client, name)


def answer(questions, wrong=()) -> dict:
    """Correct answers except for questions of concepts in `wrong`."""
    return {q["id"]: (ANSWERS[q["id"]] + 1) % 4 if q["concept_id"] in wrong else ANSWERS[q["id"]] for q in questions}


def react_goal(client, h) -> tuple[int, dict]:
    r = client.post("/goals", headers=h, json={"cluster_id": "react", "weekly_hours": 5,
                                               "deadline": (date.today() + timedelta(days=30)).isoformat()})
    assert r.status_code == 200
    body = r.json()
    assert all("correct_index" not in q and "explanation" not in q for q in body["diagnostic"])
    unknown = {q["concept_id"] for q in body["diagnostic"]} - KNOWN
    r = client.post(f"/goals/{body['goal']['id']}/diagnostic", headers=h,
                    json={"answers": answer(body["diagnostic"], wrong=unknown)})
    assert r.status_code == 200
    return body["goal"]["id"], r.json()


def take(client, h, item_id, wrong=()) -> dict:
    start = client.post(f"/items/{item_id}/test/start", headers=h).json()
    assert all("correct_index" not in q for q in start["questions"])
    r = client.post(f"/items/{item_id}/test/submit", headers=h,
                    json={"attempt_id": start["attempt_id"], "answers": answer(start["questions"], wrong)})
    assert r.status_code == 200, r.text
    return r.json()


def test_full_flow_branch_merge_certificate(client):
    h = login(client)
    goal_id, diag = react_goal(client, h)

    # A: diagnostic-correct concepts are skipped
    items = diag["path"]["items"]
    assert [i["concept_id"] for i in items] == ["react_basics", "react_hooks", "react_data_fetching"]
    assert [i["status"] for i in items] == ["available", "locked", "locked"]

    module = client.get(f"/items/{items[0]['id']}/module", headers=h).json()
    assert module["served_by"] == "mock" and module["lesson"]["title"] == "React Components & Props"
    assert module["video_url"].startswith("https://www.youtube.com/results?search_query=")

    assert take(client, h, items[0]["id"])["outcome"] == "advance"
    assert take(client, h, items[1]["id"])["outcome"] == "advance"

    # B: failing data fetching on js_fetch questions branches into js_fetch and pauses the parent
    parent_id = items[2]["id"]
    res = take(client, h, parent_id, wrong={"js_fetch"})
    assert res["outcome"] == "branch_created" and not res["passed"]
    assert all("explanation" in q for q in res["per_question"])
    path = client.get(f"/goals/{goal_id}/path", headers=h).json()
    parent = path["items"][2]
    assert parent["status"] == "paused"
    branch = parent["branches"][0]
    assert [i["concept_id"] for i in branch["items"]] == ["js_fetch"]
    assert path["active_branches"][0]["gap_concepts"] == ["Fetch API"]

    # C: passing the branch merges back into the SAME parent item
    res = take(client, h, branch["items"][0]["id"])
    assert res["outcome"] == "merged"
    path = client.get(f"/goals/{goal_id}/path", headers=h).json()
    assert path["items"][2]["id"] == parent_id and path["items"][2]["status"] == "in_progress"
    assert path["active_branches"] == []

    # D: mastering all React concepts issues a verifiable certificate
    res = take(client, h, parent_id)
    assert res["outcome"] == "goal_completed"
    [cert] = res["new_certificates"]
    assert cert["cluster_id"] == "react"
    v = client.get(f"/verify/{cert['public_id']}").json()
    assert v["valid"] and v["holder"] == "ada" and v["cluster_name"] == "React Mastery"
    pdf = client.get(f"/certificates/{cert['public_id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get("/verify/nope").json() == {"valid": False}
    path = client.get(f"/goals/{goal_id}/path", headers=h).json()
    assert path["pacing"]["progress_pct"] == 100 and path["goal"]["status"] == "completed"


def test_attempt_started_before_branch_is_stale_after_merge(client):
    h = login(client)
    _, diag = react_goal(client, h)
    a, b, parent = (i["id"] for i in diag["path"]["items"])
    take(client, h, a)
    take(client, h, b)
    old = client.post(f"/items/{parent}/test/start", headers=h).json()
    assert take(client, h, parent, wrong={"js_fetch"})["outcome"] == "branch_created"
    branch_item = client.get(f"/items/{parent}/module", headers=h).json()["item"]["branches"][0]["items"][0]
    assert take(client, h, branch_item["id"])["outcome"] == "merged"
    r = client.post(f"/items/{parent}/test/submit", headers=h,
                    json={"attempt_id": old["attempt_id"], "answers": answer(old["questions"])})
    assert r.status_code == 409


def test_auth_and_ownership(client):
    assert client.get("/goals").status_code == 401  # not signed in
    assert client.get("/goals", headers={"Authorization": "Bearer nope"}).status_code == 401
    h1, h2 = login(client, "ada"), login(client, "bob")
    assert login(client, "ada")["X-Test-User-Id"] == h1["X-Test-User-Id"]  # same account, new session
    goal_id, diag = react_goal(client, h1)
    assert client.get(f"/goals/{goal_id}/path", headers=h2).status_code == 404
    assert client.get(f"/items/{diag['path']['items'][0]['id']}/module", headers=h2).status_code == 404
    assert client.post(f"/goals/{goal_id}/diagnostic", headers=h1, json={"answers": {}}).status_code == 409
    locked = diag["path"]["items"][1]["id"]
    assert client.post(f"/items/{locked}/test/start", headers=h1).status_code == 409
    assert [c["id"] for c in client.get("/clusters").json()] == ["frontend", "javascript", "react", "backend", "database",
                                                                 "mern"]
