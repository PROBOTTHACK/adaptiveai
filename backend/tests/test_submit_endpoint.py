"""POST /items/{id}/test/submit through the real app (TestClient, isolated in-memory DB, mock mode)."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db, init_db
from app.engine import graph
from app.main import app
from app.models import Certificate, PathItem, TestAttempt

ANSWERS = {q["id"]: q["correct_index"] for qs in graph.question_bank().values() for q in qs}
RESPONSE_KEYS = {"overall", "concept_scores", "passed", "per_question", "outcome", "branch_id", "new_certificates", "concept_names"}


@pytest.fixture
def env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    init_db(engine)
    make = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with make() as s:
            yield s

    app.dependency_overrides[get_db] = override
    yield TestClient(app), make
    app.dependency_overrides.clear()


def answer(questions, wrong=()):
    return {q["id"]: (ANSWERS[q["id"]] + 1) % 4 if q["concept_id"] in wrong else ANSWERS[q["id"]] for q in questions}


def goal(client, cluster, known, name="ada"):
    h = {"X-User-Id": str(client.post("/login", json={"name": name}).json()["user_id"])}
    body = client.post("/goals", headers=h, json={"cluster_id": cluster, "weekly_hours": 5,
                                                  "deadline": (date.today() + timedelta(days=30)).isoformat()}).json()
    answers = {q["id"]: ANSWERS[q["id"]] if q["concept_id"] in known else (ANSWERS[q["id"]] + 1) % 4 for q in body["diagnostic"]}
    path = client.post(f"/goals/{body['goal']['id']}/diagnostic", headers=h, json={"answers": answers}).json()["path"]
    return h, body["goal"]["id"], path["items"]


def start(client, h, item_id):
    r = client.post(f"/items/{item_id}/test/start", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def submit(client, h, item_id, attempt, wrong=()):
    return client.post(f"/items/{item_id}/test/submit", headers=h,
                       json={"attempt_id": attempt["attempt_id"], "answers": answer(attempt["questions"], wrong)})


def test_valid_submission_returns_documented_shape_and_is_persisted(env):
    client, make = env
    h, gid, items = goal(client, "react", {"html_basics", "js_basics", "js_functions", "js_async", "js_fetch"})
    att = start(client, h, items[0]["id"])
    r = submit(client, h, items[0]["id"], att)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == RESPONSE_KEYS
    assert body["outcome"] == "advance" and body["passed"] is True and body["overall"] == 1.0
    assert len(body["per_question"]) == len(att["questions"])
    assert all({"question_id", "correct", "correct_index", "explanation"} <= set(p) for p in body["per_question"])
    with make() as db:  # committed: visible from a fresh session
        row = db.get(TestAttempt, att["attempt_id"])
        assert row.responses is not None and row.passed is True and row.overall == 1.0
        assert db.get(PathItem, items[0]["id"]).status == "passed"
        assert db.get(PathItem, items[1]["id"]).status == "available"
    nxt = client.get(f"/goals/{gid}/path", headers=h).json()["items"]
    assert [i["status"] for i in nxt] == ["passed", "available", "locked"]


def test_failing_own_concept_is_retry_and_keeps_item_open(env):
    client, _ = env
    h, gid, items = goal(client, "react", {"html_basics", "js_basics", "js_functions", "js_async", "js_fetch"})
    att = start(client, h, items[0]["id"])
    body = submit(client, h, items[0]["id"], att, wrong={"react_basics"}).json()
    assert body["outcome"] == "retry" and body["passed"] is False and body["branch_id"] is None
    assert client.get(f"/goals/{gid}/path", headers=h).json()["items"][0]["status"] == "in_progress"
    # a fresh attempt is allowed and gradable
    assert submit(client, h, items[0]["id"], start(client, h, items[0]["id"])).json()["outcome"] == "advance"


def test_duplicate_submission_is_rejected_without_changing_state(env):
    client, make = env
    h, gid, items = goal(client, "react", {"html_basics", "js_basics", "js_functions", "js_async", "js_fetch"})
    att = start(client, h, items[0]["id"])
    assert submit(client, h, items[0]["id"], att).status_code == 200
    before = client.get(f"/goals/{gid}/path", headers=h).json()
    dup = submit(client, h, items[0]["id"], att, wrong={"react_basics"})
    assert dup.status_code == 409 and dup.json()["detail"] == "attempt already submitted"
    assert client.get(f"/goals/{gid}/path", headers=h).json() == before
    with make() as db:
        assert db.get(TestAttempt, att["attempt_id"]).passed is True  # first grading stands


def test_superseded_attempt_is_rejected(env):
    client, _ = env
    h, _, items = goal(client, "react", {"html_basics", "js_basics", "js_functions", "js_async", "js_fetch"})
    old = start(client, h, items[0]["id"])
    new = start(client, h, items[0]["id"])
    r = submit(client, h, items[0]["id"], old)
    assert r.status_code == 409 and "only the newest attempt" in r.json()["detail"]
    assert submit(client, h, items[0]["id"], new).status_code == 200


def test_attempt_for_another_item_is_not_found(env):
    client, _ = env
    h, _, items = goal(client, "react", {"html_basics", "js_basics", "js_functions", "js_async", "js_fetch"})
    att = start(client, h, items[0]["id"])
    assert submit(client, h, items[1]["id"], att).status_code == 404


def test_prerequisite_gap_branches_and_pauses_parent(env):
    client, _ = env
    h, gid, items = goal(client, "react", {"html_basics", "js_basics", "js_functions", "js_async", "js_fetch"})
    for it in items[:2]:
        submit(client, h, it["id"], start(client, h, it["id"]))
    body = submit(client, h, items[2]["id"], start(client, h, items[2]["id"]), wrong={"js_fetch"}).json()
    assert body["outcome"] == "branch_created" and body["branch_id"] is not None
    parent = client.get(f"/goals/{gid}/path", headers=h).json()["items"][2]
    assert parent["status"] == "paused" and parent["branches"][0]["id"] == body["branch_id"]


def test_single_module_goal_completes_once_with_one_certificate(env):
    """The reported case: Frontend Foundations with HTML known -> one CSS module -> goal_completed."""
    client, make = env
    h, gid, items = goal(client, "frontend", {"html_basics"})
    assert [i["concept_id"] for i in items] == ["css_basics"]
    att = start(client, h, items[0]["id"])
    r = submit(client, h, items[0]["id"], att)
    assert r.status_code == 200
    body = r.json()
    assert body["outcome"] == "goal_completed"
    [cert] = body["new_certificates"]
    assert cert["cluster_id"] == "frontend" and cert["issued_at"]
    path = client.get(f"/goals/{gid}/path", headers=h).json()
    assert path["goal"]["status"] == "completed" and [c["public_id"] for c in path["certificates"]] == [cert["public_id"]]
    assert client.get(f"/verify/{cert['public_id']}").json()["valid"] is True
    assert submit(client, h, items[0]["id"], att).status_code == 409  # duplicate after completion
    with make() as db:
        assert db.scalar(select(func.count()).select_from(Certificate)) == 1
