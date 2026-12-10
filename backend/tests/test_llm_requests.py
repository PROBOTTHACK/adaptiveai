"""Every provider HTTP request is recorded on its own (`llm_requests`): each model, fallbacks and repairs, with the HTTP
status of failures; MERN-track calls with no goal too. No prompt or response text is stored."""
import json

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import db as appdb, llm
from app.agents import curriculum
from app.llm import requests_log, router
from app.models import LlmRequest

PROVIDERS = [{"name": "a", "base_url": "https://a.test/v1", "key_env": "A_KEY", "model": "m1", "fallback_models": ["m2"]},
             {"name": "b", "base_url": "https://b.test/v1", "key_env": "B_KEY", "model": "m"}]
MSGS = router.messages("SYSTEM-PROMPT", "Goal: become a chef")
GOOD = json.dumps({"role": "Chef"})


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("A_KEY", "secret-a")
    monkeypatch.setenv("B_KEY", "secret-b")
    llm._cooldown_until.clear()
    llm._last_call.clear()


def ok(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                     "usage": {"prompt_tokens": 7, "completion_tokens": 3}})


def run(handler, **kw):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return router.generate("goal_parse", MSGS, curriculum.ParsedGoal, mode="live", providers=PROVIDERS, client=client,
                           sleep=lambda _: None, **kw)


def test_each_model_and_failure_is_its_own_row_with_its_status(llm_requests):
    def handler(req):
        model = json.loads(req.content)["model"]
        host = req.url.host
        if host == "a.test" and model == "m1":
            return httpx.Response(404, json={"error": "no such model"})
        if host == "a.test":
            return httpx.Response(503)
        return ok(GOOD)

    with router.log_to(None, 42):
        res = run(handler)
    assert res.data["role"] == "Chef"
    assert [(r["provider"], r["model"], r["status"], r["outcome"]) for r in llm_requests] == [
        ("a", "m1", 404, "http_404"), ("a", "m2", 503, "http_5xx"), ("b", "m", 200, "ok")]
    assert all(r["task"] == "goal_parse" and r["goal_id"] == 42 for r in llm_requests)
    assert llm_requests[-1]["tokens_in"] == 7 and llm_requests[-1]["tokens_out"] == 3
    text = json.dumps(llm_requests, default=str)
    assert "SYSTEM-PROMPT" not in text and "chef" not in text.lower() and "secret" not in text


def test_invalid_then_repair_timeout_and_429(llm_requests):
    replies = iter([ok("not json"), ok(GOOD)])
    run(lambda req: next(replies))
    assert [(r["attempt"], r["outcome"]) for r in llm_requests] == [("first", "invalid"), ("repair", "ok")]

    llm_requests.clear()
    llm._cooldown_until.clear()

    def slow_then_busy(req):
        if req.url.host == "a.test":
            raise httpx.ReadTimeout("slow", request=req)
        return httpx.Response(429)

    run(slow_then_busy)
    assert [(r["provider"], r["outcome"], r["status"]) for r in llm_requests] == [
        ("a", "timeout", None), ("b", "http_429", 429)]


def test_mern_track_lessons_are_recorded_without_a_goal(llm_requests):
    lesson = {"title": "T", "summary": " ".join(["word"] * 160), "key_points": ["a", "b", "c"],
              "snippets": [{"language": "js", "title": "t", "code": "x", "explanation": "e"}],
              "practice": {"title": "p", "description": "d", "steps": ["s"]}}
    client = httpx.Client(transport=httpx.MockTransport(lambda req: ok(json.dumps(lesson))))
    data, by = llm.generate_lesson("js_basics", providers=PROVIDERS, client=client, sleep=lambda _: None)
    assert by == "a" and data["title"] == "T"
    assert [(r["task"], r["goal_id"], r["outcome"]) for r in llm_requests] == [("lesson", None, "ok")]


def test_a_broken_sink_never_breaks_the_call(monkeypatch):
    def boom(_row):
        raise RuntimeError("disk full")

    monkeypatch.setattr(requests_log, "SINK", boom)
    assert run(lambda req: ok(GOOD)).data["role"] == "Chef"


def test_the_default_sink_writes_one_row_in_its_own_session(monkeypatch, tmp_path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'r.db').as_posix()}")
    appdb.init_db(eng)
    monkeypatch.setattr(appdb, "SessionLocal", sessionmaker(bind=eng))
    monkeypatch.setattr(requests_log, "SINK", requests_log._write_db)
    requests_log.record(provider="groq", model="m", status=200, outcome="ok", latency_ms=12, tokens_in=1)
    with sessionmaker(bind=eng)() as s:
        [row] = s.query(LlmRequest).all()
    assert (row.provider, row.outcome, row.latency_ms, row.tokens_in, row.task) == ("groq", "ok", 12, 1, "")
