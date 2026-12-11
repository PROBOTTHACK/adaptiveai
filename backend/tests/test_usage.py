"""M9a: AI usage numbers (engine/usage.py) and GET /usage (only the caller's goals)."""
from datetime import datetime, timezone

from app.engine import usage
from app.models import AgentRun, LlmRequest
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


def test_requests_summary_per_model_per_provider_and_total():
    base = dict(created_at=datetime(2026, 12, 9, 10), task="lesson_compose", latency_ms=1000, tokens_in=10,
                tokens_out=5, attempt="first", status=200, goal_id=1)
    rows = [{**base, "provider": "gemini", "model": "flash", "outcome": "ok"}] * 2 + [
        {**base, "provider": "gemini", "model": "flash", "outcome": "invalid"},
        {**base, "provider": "gemini", "model": "pro", "outcome": "http_5xx", "status": 503, "tokens_in": 0},
        *[{**base, "provider": "openrouter", "model": "x:free", "outcome": "http_404", "status": 404,
           "tokens_in": 0, "tokens_out": 0, "created_at": datetime(2026, 12, 10)}] * 3]
    out = usage.requests_summary(rows)
    flash, pro, free = out["by_model"]
    assert (flash["model"], flash["requests"], flash["ok"], flash["invalid"], flash["failed"]) == ("flash", 3, 2, 1, 0)
    assert flash["flags"] == [] and pro["outcomes"] == {"http_5xx": 1}
    assert free["flags"] == ["failing", "rejected"] and free["outcomes"] == {"http_404": 3}
    gemini, openrouter = out["by_provider"]
    assert (gemini["requests"], gemini["ok"], gemini["models"]) == (4, 2, 2) and openrouter["ok_rate"] == 0
    t = out["totals"]
    assert (t["requests"], t["ok"], t["invalid"], t["failed"], t["tokens_in"]) == (7, 2, 1, 4, 30)
    assert out["by_day"] == [{"day": "2026-12-09", "requests": 4, "ok": 2, "invalid": 1, "failed": 1},
                             {"day": "2026-12-10", "requests": 3, "ok": 0, "invalid": 0, "failed": 3}]


def test_usage_endpoint_scopes_mine_goal_and_whole_app(api, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "ADMIN_EMAILS", {"ada@example.com"})  # the whole app is admin-only
    client, make = api
    h, other = login(client), login(client, "bob")
    assert client.get("/usage", headers=other, params={"scope": "all"}).status_code == 403
    mine = roadmap(client, h).json()["goal"]["id"]
    theirs = roadmap(client, other).json()["goal"]["id"]
    now = datetime.now(timezone.utc)
    req = dict(created_at=now, model="m", task="lesson_compose", agent="content", attempt="first", status=200,
               outcome="ok", latency_ms=900, tokens_in=10, tokens_out=5)
    with make() as s:
        s.add_all([AgentRun(goal_id=mine, agent="x", task="goal_parse", provider="groq", model="m", ok=True,
                            latency_ms=500, tokens_in=10, tokens_out=5, created_at=now),
                   AgentRun(goal_id=theirs, agent="x", task="goal_parse", provider="groq", model="m", ok=True,
                            latency_ms=500, created_at=now),
                   LlmRequest(goal_id=mine, provider="gemini", **req),
                   LlmRequest(goal_id=mine, provider="openrouter", **{**req, "outcome": "http_404", "status": 404}),
                   LlmRequest(goal_id=theirs, provider="groq", **req),
                   LlmRequest(goal_id=None, provider="groq", **req)])  # a MERN-track lesson: no goal
        s.commit()
        runs_mine = s.query(AgentRun).filter(AgentRun.goal_id == mine).count()
    out = client.get("/usage", headers=h).json()
    assert out["scope"] == "mine" and out["tasks"]["totals"]["calls"] == runs_mine and "today" in out
    assert [(m["provider"], m["outcomes"]) for m in out["requests"]["by_model"]] == [
        ("gemini", {"ok": 1}), ("openrouter", {"http_404": 1})]
    whole = client.get("/usage", headers=h, params={"scope": "all"}).json()["requests"]
    assert whole["totals"]["requests"] == 4 and {p["provider"]: p["requests"] for p in whole["by_provider"]} == {
        "gemini": 1, "groq": 2, "openrouter": 1}
    assert client.get("/usage", headers=h, params={"goal": mine}).json()["requests"]["totals"]["requests"] == 2
    assert client.get("/usage", headers=h, params={"goal": theirs}).status_code == 404
    assert client.get("/usage", headers=h, params={"scope": "nope"}).status_code == 422
    assert client.get("/usage", headers=h, params={"days": 30}).json()["days"] == 30


def test_usage_without_the_requests_table_reports_not_recording(api):
    """An API that has not migrated to 0012 yet: 200 with recording false, never a 500."""
    from sqlalchemy import text
    client, make = api
    h = login(client)
    with make() as s:
        s.execute(text("DROP TABLE llm_requests"))
        s.commit()
    out = client.get("/usage", headers=h)
    assert out.status_code == 200
    body = out.json()
    assert body["recording"] is False and body["requests"]["totals"]["requests"] == 0
