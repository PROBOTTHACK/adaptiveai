"""LLM trace (llm/trace.py), per-call timeout cap, provider skipping after a timeout, and an honest error with the
log row kept when a live roadmap build fails."""
import json
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app import config, llm
from app.agents import curriculum
from app.llm import router, trace
from app.models import AgentRun, Goal, Job
from test_roadmap import login, provider_replying, roadmap

ROOT = Path(__file__).resolve().parents[2]
PROVIDERS = [{"name": "a", "base_url": "https://a.test/v1", "key_env": "A_KEY", "model": "m", "fallback_models": ["m2"]},
             {"name": "b", "base_url": "https://b.test/v1", "key_env": "B_KEY", "model": "m"}]
MSGS = router.messages("SYSTEM-PROMPT", "Goal: become a chef")


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("A_KEY", "secret-key-a")
    monkeypatch.setenv("B_KEY", "secret-key-b")
    llm._cooldown_until.clear()
    llm._last_call.clear()


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def ok(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                     "usage": {"prompt_tokens": 7, "completion_tokens": 3}})


def no_sleep(_):
    return None


def test_each_request_is_traced_with_prompt_response_and_outcome(db):
    replies = iter(["not json", json.dumps({"role": "Chef"})])
    client = client_for(lambda req: ok(next(replies)))
    with router.log_to(db, 42):
        res = router.generate("goal_parse", MSGS, curriculum.ParsedGoal, mode="live", providers=PROVIDERS,
                              client=client, sleep=no_sleep)
    assert res.data["role"] == "Chef"
    rows = [r for r in trace.read() if r["event"] == "llm_call"]
    assert [(r["outcome"], r["attempt"], r["provider"]) for r in rows] == [("invalid", "first", "a"), ("ok", "repair", "a")]
    assert rows[0]["system"] == "SYSTEM-PROMPT" and rows[0]["user"] == "Goal: become a chef"
    assert rows[0]["response"] == "not json" and rows[0]["detail"]
    assert "Invalid output" in rows[1]["user"]  # the repair prompt is what was sent the second time
    assert rows[1]["tokens_in"] == 7 and all(r["task"] == "goal_parse" and r["goal_id"] == 42 for r in rows)
    text = Path(config.LLM_TRACE_FILE).read_text(encoding="utf-8")
    assert "secret-key" not in text and "Authorization" not in text and "Bearer" not in text


def test_trace_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(config, "LLM_TRACE", False)
    router.generate("goal_parse", MSGS, curriculum.ParsedGoal, mode="mock")
    assert not Path(config.LLM_TRACE_FILE).exists()


def test_mock_calls_are_traced_with_their_prompt():
    router.generate("goal_parse", MSGS, curriculum.ParsedGoal, mode="mock")
    [row] = trace.read()
    assert (row["outcome"], row["provider"], row["user"]) == ("mock", "mock", "Goal: become a chef")


def test_a_timeout_skips_the_providers_other_models_and_call_s_caps_the_request(db, monkeypatch):
    seen = []

    def handler(req):
        seen.append((req.url.host, json.loads(req.content)["model"], req.extensions["timeout"]["read"]))
        if req.url.host == "a.test":
            raise httpx.ReadTimeout("slow", request=req)
        return ok(json.dumps({"role": "Chef"}))

    monkeypatch.setitem(router._CONF["tasks"], "goal_parse", {**router.profile("goal_parse"), "call_s": 7})
    with router.log_to(db):
        res = router.generate("goal_parse", MSGS, curriculum.ParsedGoal, mode="live", providers=PROVIDERS,
                              client=client_for(handler), sleep=no_sleep)
    assert res.source == "b"
    assert [(h, m) for h, m, _ in seen] == [("a.test", "m"), ("b.test", "m")]  # a's fallback model m2 was skipped
    assert all(t <= 7 for _, _, t in seen)
    assert [r["outcome"] for r in trace.read()] == ["timeout", "ok"]


def test_the_error_code_names_the_failure(db):
    with router.log_to(db):
        res = router.generate("goal_parse", MSGS, curriculum.ParsedGoal, mode="live", providers=PROVIDERS[1:],
                              client=client_for(lambda req: httpx.Response(429)), sleep=no_sleep)
    assert res.data is None and router.last_error() == "http_429:b/m"
    assert db.scalars(select(AgentRun)).one().error == "http_429:b/m"


def test_failed_live_build_keeps_its_log_rows_and_says_why(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    provider_replying(monkeypatch, lambda text: (500, "upstream down"))
    h = login(client)
    goal_id = roadmap(client, h, text="become a pastry chef").json()["goal"]["id"]
    with make() as s:
        job = s.scalars(select(Job).where(Job.goal_id == goal_id)).one()
        runs = list(s.scalars(select(AgentRun).where(AgentRun.goal_id == goal_id).order_by(AgentRun.id)))
        assert s.get(Goal, goal_id).curriculum_status == "failed"
    assert job.status == "failed" and job.error.startswith('Our AI planner couldn\'t design a roadmap for "')
    assert "Try one of" not in job.error and "upstream" not in job.error
    assert [r.task for r in runs] == ["goal_parse", "skill_synthesis"]  # kept despite the rollback
    assert runs[0].error == "http_5xx:fake/m" and not runs[1].ok
    stages = [r for r in trace.read() if r["event"] in ("job", "job_stage")]
    assert stages[-1]["status"] == "failed" and stages[-1]["job_id"] == job.id


def test_planner_error_messages():
    assert "took too long" in str(curriculum._planner_failed("X", "timeout:groq/m"))
    assert "rate limit" in str(curriculum._planner_failed("X", "cooldown"))
    assert "not usable" in str(curriculum._planner_failed("X", "rejected"))
    assert "did not answer" in str(curriculum._planner_failed("X", None))


def test_trace_script_filters(tmp_path):
    f = tmp_path / "t.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in [
        {"at": "2026-12-09T10:00:00.000", "event": "llm_call", "task": "goal_parse", "outcome": "ok", "goal_id": 1,
         "provider": "groq", "model": "m", "system": "S", "user": "U-PROMPT", "response": "{}"},
        {"at": "2026-12-09T10:00:01.000", "event": "llm_call", "task": "skill_synthesis", "outcome": "timeout",
         "goal_id": 1, "provider": "gemini", "model": "g"},
        {"at": "2026-12-09T10:00:02.000", "event": "job", "job": "build_curriculum", "status": "failed", "goal_id": 2},
    ]) + "\nbroken line\n", encoding="utf-8")
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "llm_trace.py"), "--file", str(f), *a],
                                    capture_output=True, text=True, timeout=60).stdout
    out = run("--failed")
    assert "skill_synthesis [timeout] gemini/g" in out and "goal_parse" not in out
    assert "U-PROMPT" in run("--goal", "1", "--full") and "U-PROMPT" not in run("--goal", "1")
    assert "build_curriculum failed" in run("--goal", "2")
