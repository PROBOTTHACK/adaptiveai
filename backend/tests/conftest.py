import os
import re
import random
from datetime import date, timedelta

os.environ["LLM_MODE"] = "mock"  # tests always run mock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import init_db
from app.engine.branching import submit_attempt
from app.engine.path_builder import create_goal, submit_diagnostic
from app.engine.test_builder import start_attempt
from app.models import PathItem, User


@pytest.fixture(autouse=True)
def no_real_provider_keys(monkeypatch, request):
    """`.env` may hold real keys: no test may reach a real provider, even when it switches to live mode.
    Only tests marked `live` (opt-in: `pytest -m live`) keep them."""
    from app import llm
    if request.node.get_closest_marker("live"):
        return
    monkeypatch.delenv("SEARCH_API_KEY", raising=False)
    for p in llm.load_providers():
        monkeypatch.delenv(p["key_env"], raising=False)


@pytest.fixture(autouse=True)
def fast_passwords(monkeypatch):
    """Cheap scrypt settings in tests (the stored hash records its own parameters) and a fresh sign-in throttle."""
    from app import auth
    monkeypatch.setattr(auth, "SCRYPT", {"n": 2 ** 4, "r": 8, "p": 1})
    auth.reset_throttle()


PASSWORD = "correct horse battery"


def sign_in(client, name="ada") -> dict:
    """Register `<name>@example.com` (or sign in when it exists) and return a Bearer header. Cookies are cleared so
    each request authenticates only with the header it sends (tests mix several users on one client)."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "user"
    body = {"email": f"{slug}@example.com", "password": PASSWORD}
    r = client.post("/auth/register?token=1", json={**body, "name": name})
    if r.status_code == 409:
        r = client.post("/auth/login?token=1", json=body)
    assert r.status_code in (200, 201), r.text
    client.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}", "X-Test-User-Id": str(r.json()["user_id"])}


@pytest.fixture(autouse=True)
def private_trace_and_templates(monkeypatch, tmp_path):
    """Every test writes its LLM trace and role packs under its own tmp dir, never the dev ones."""
    from app import config
    monkeypatch.setattr(config, "LLM_TRACE_FILE", str(tmp_path / "llm_trace.jsonl"))
    monkeypatch.setattr(config, "LEARNED_DIR", str(tmp_path / "learned"))


@pytest.fixture(autouse=True)
def llm_requests(monkeypatch):
    """Provider requests (llm/requests_log.py) go to this list, never to the dev database."""
    from app.llm import requests_log
    rows: list[dict] = []
    monkeypatch.setattr(requests_log, "SINK", rows.append)
    return rows


@pytest.fixture(autouse=True)
def daily_caps(monkeypatch):
    """Daily limits (llm/caps.py) start empty and never read the dev database."""
    from app.llm import caps
    caps.reset()
    monkeypatch.setattr(caps, "SEED", lambda provider, model, since: (0, False))
    yield caps
    caps.reset()


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    init_db(engine)
    with Session(engine) as s:
        yield s


def make_goal(db, cluster="react", known=(), seed=0, proposer=None):
    """Goal whose diagnostic is answered correctly exactly for concepts in `known` (optional path proposer)."""
    user = db.scalar(select(User).where(User.name == "t")) or User(name="t")
    db.add(user)
    db.flush()
    goal = create_goal(db, user.id, cluster, date.today() + timedelta(days=28), 5, random.Random(seed))
    answers = {q["id"]: q["correct_index"] if q["concept_id"] in known else (q["correct_index"] + 1) % 4
               for q in goal.diagnostic}
    submit_diagnostic(db, goal, answers, proposer)
    return goal


def answers_for(attempt, wrong=()):
    """Correct answers except for questions whose concept is in `wrong`."""
    return {q["id"]: (q["correct_index"] + 1) % 4 if q["concept_id"] in wrong else q["correct_index"]
            for q in attempt.questions}


def take(db, item, wrong=(), seed=0):
    """Start and submit a test for `item`, getting `wrong` concepts' questions wrong."""
    attempt = start_attempt(db, item, random.Random(seed))
    return submit_attempt(db, attempt, answers_for(attempt, wrong))


def main_item(db, goal, concept_id):
    return db.scalar(select(PathItem).where(PathItem.goal_id == goal.id, PathItem.kind == "main",
                                            PathItem.concept_id == concept_id))


def branch_items(db, branch_id):
    return list(db.scalars(select(PathItem).where(PathItem.branch_id == branch_id).order_by(PathItem.position)))


JS_AND_HTML = ("js_basics", "js_functions", "js_async", "js_fetch", "html_basics")


# --- HTTP-level helpers: the real app on an isolated in-memory DB (never the development database) ---

@pytest.fixture
def api():
    """(TestClient, sessionmaker) with get_db overridden to a fresh in-memory SQLite."""
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db import get_db
    from app.main import app

    pg = os.getenv("TEST_DATABASE_URL")  # e.g. postgresql+psycopg://...: run the HTTP tests on Postgres
    if pg:
        from sqlalchemy import text

        from app.db import make_engine
        engine = make_engine(pg)
        with engine.begin() as conn:  # a fresh schema (drop_all can't order the branches <-> path_items cycle)
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    init_db(engine)
    make = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with make() as s:
            yield s

    app.dependency_overrides[get_db] = override
    yield TestClient(app), make
    app.dependency_overrides.clear()
    engine.dispose()


def bank_answers() -> dict:
    from app.engine import graph
    return {q["id"]: q["correct_index"] for qs in graph.question_bank().values() for q in qs}


def http_answers(questions, wrong=()) -> dict:
    """Correct answers except for questions whose concept is in `wrong` (looked up server-side, never from the client)."""
    key = bank_answers()
    return {q["id"]: (key[q["id"]] + 1) % 4 if q["concept_id"] in wrong else key[q["id"]] for q in questions}


def api_goal(client, cluster, known, name="ada"):
    """Log in, create a goal and answer its diagnostic correctly exactly for `known`. Returns (headers, goal_id, items)."""
    h = sign_in(client, name)
    body = client.post("/goals", headers=h, json={"cluster_id": cluster, "weekly_hours": 5,
                                                  "deadline": (date.today() + timedelta(days=30)).isoformat()}).json()
    wrong = {q["concept_id"] for q in body["diagnostic"]} - set(known)
    path = client.post(f"/goals/{body['goal']['id']}/diagnostic", headers=h,
                       json={"answers": http_answers(body["diagnostic"], wrong)}).json()["path"]
    return h, body["goal"]["id"], path["items"]


def pass_item(client, h, item_id, wrong=()) -> dict:
    """Start and submit a test for an item through HTTP; asserts 200 and returns the submit body."""
    att = client.post(f"/items/{item_id}/test/start", headers=h)
    assert att.status_code == 200, att.text
    att = att.json()
    r = client.post(f"/items/{item_id}/test/submit", headers=h,
                    json={"attempt_id": att["attempt_id"], "answers": http_answers(att["questions"], wrong)})
    assert r.status_code == 200, r.text
    return r.json()
