"""M9a: AI usage numbers (engine/usage.py) and GET /usage (only the caller's goals)."""
from datetime import datetime, timezone

from app.engine import usage
from app.llm import trace
from app.models import AgentRun
from test_roadmap import login, roadmap

RUN = dict(task="lesson_compose", provider="gemini", model="g-flash", ok=True, fallback_used=False, latency_ms=1000,
           tokens_in=100, tokens_out=50, error=None, created_at=datetime(2026, 12, 9, 10))


def test_percentile_nearest_rank():
    xs = list(range(1, 101))
    assert usage.percentile(xs, 50) == 50 and usage.percentile(xs, 95) == 95 and usage.percentile([], 95) == 0
    assert usage.percentile([7], 95) == 7


def test_summarize_groups_totals_latency_and_flags():
    runs = [{**RUN, "latency_ms": ms} for ms in (1000, 2000, 3000, 40000)]
    runs += [{**RUN, "task": "goal_parse", "provider": "groq", "model": "llama", "ok": False, "error": "timeout:groq/x",
              "created_at": datetime(2026, 12, 10)} for _ in range(3)]
    runs += [{**RUN, "task": "node_verify", "provider": "none", "model": "", "ok": False, "fallback_used": True,
              "tokens_in": 0, "tokens_out": 0}]
    out = usage.summarize(runs, {"lesson_compose": 30.0, "goal_parse": 8.0})
    t = out["totals"]
    assert t["calls"] == 8 and t["ok"] == 4 and t["fallback"] == 1 and t["failed"] == 3 and t["tokens_in"] == 700
    lesson = next(x for x in out["by_task"] if x["task"] == "lesson_compose")
    assert lesson["p50_ms"] == 2000 and lesson["p95_ms"] == 40000 and lesson["flags"] == ["slow"]
    parse = next(x for x in out["by_task"] if x["task"] == "goal_parse")
    assert parse["flags"] == ["failing"] and parse["errors"] == {"timeout": 3}
    verify = next(x for x in out["by_task"] if x["task"] == "node_verify")
    assert verify["flags"] == ["fallback-heavy"] and verify["budget_s"] is None
    assert out["by_day"] == [{"day": "2026-12-09", "calls": 5, "ok": 4, "fallback": 1, "failed": 0},
                             {"day": "2026-12-10", "calls": 3, "ok": 0, "fallback": 0, "failed": 3}]
    assert {(f["task"], tuple(f["flags"])) for f in out["flags"]} == {
        ("lesson_compose", ("slow",)), ("goal_parse", ("failing",)), ("node_verify", ("fallback-heavy",))}


def test_slots_count_provider_request_outcomes():
    rows = [{"event": "llm_call", "provider": "gemini", "model": "lite", "outcome": "http_5xx"}] * 3 + [
        {"event": "llm_call", "provider": "groq", "model": "m", "outcome": "ok"},
        {"event": "llm_call", "provider": "groq", "model": "m", "outcome": "invalid"},
        {"event": "llm_call", "outcome": "no_provider"},  # no request was made
        {"event": "job", "status": "done"}]
    assert usage.slots(rows) == [
        {"slot": "gemini/lite", "requests": 3, "outcomes": {"http_5xx": 3}, "failing": True},
        {"slot": "groq/m", "requests": 2, "outcomes": {"ok": 1, "invalid": 1}, "failing": False}]


def test_usage_endpoint_counts_only_the_callers_goals(api):
    client, make = api
    h, other = login(client), login(client, "bob")
    mine = roadmap(client, h).json()["goal"]["id"]
    theirs = roadmap(client, other).json()["goal"]["id"]
    now = datetime.now(timezone.utc)
    with make() as s:
        s.add_all([AgentRun(goal_id=mine, agent="x", task="goal_parse", provider="groq", model="m", ok=True,
                            latency_ms=500, tokens_in=10, tokens_out=5, created_at=now),
                   AgentRun(goal_id=theirs, agent="x", task="goal_parse", provider="groq", model="m", ok=True,
                            latency_ms=500, created_at=now)])
        s.commit()
    trace.write("llm_call", goal_id=mine, provider="gemini", model="lite", outcome="http_5xx")
    trace.write("llm_call", goal_id=theirs, provider="gemini", model="lite", outcome="http_5xx")
    with make() as s:
        mine_before = s.query(AgentRun).filter(AgentRun.goal_id == mine).count()
    out = client.get("/usage", headers=h).json()
    assert out["totals"]["calls"] == mine_before and out["days"] == 7 and "today" in out
    assert out["slots"] == [{"slot": "gemini/lite", "requests": 1, "outcomes": {"http_5xx": 1}, "failing": False}]
    assert client.get("/usage", headers=h, params={"goal": mine}).json()["totals"]["calls"] == mine_before
    assert client.get("/usage", headers=h, params={"goal": theirs}).status_code == 404
    assert client.get("/usage", headers=h, params={"days": 30}).json()["days"] == 30
