"""A busy SQLite database never turns into a 500 (WAL, 30s busy timeout, commit before LLM calls, 503 last resort), and
every real provider request is counted in the API terminal (`llm.counter`, `scripts/llm_trace.py --stats`)."""
import importlib.util
import json
import logging
import threading
import time
from datetime import date, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import db as appdb, llm
from app.agents import curriculum
from app.llm import counter, router
from app.models import WebCache
from app.services import web

ROOT = Path(__file__).resolve().parents[2]


def file_engine(tmp_path):
    eng = appdb.make_engine(f"sqlite:///{(tmp_path / 'busy.db').as_posix()}")
    appdb.init_db(eng)
    return eng


def test_sqlite_file_engines_use_wal_and_a_long_busy_timeout(tmp_path):
    with file_engine(tmp_path).connect() as c:
        assert c.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert c.execute(text("PRAGMA busy_timeout")).scalar() == appdb.BUSY_TIMEOUT_S * 1000


def test_a_write_waits_for_another_writer_instead_of_failing(tmp_path):
    eng = file_engine(tmp_path)
    held = threading.Event()

    def background_job():
        with Session(eng) as s:
            s.add(WebCache(key="a", provider="t", query="q", hits=[]))
            s.flush()  # holds the write lock, like a build in the middle of its work
            held.set()
            time.sleep(1.0)
            s.commit()

    t = threading.Thread(target=background_job)
    t.start()
    held.wait(5)
    with Session(eng) as s:  # the request: must wait, not raise "database is locked"
        s.add(WebCache(key="b", provider="t", query="q", hits=[]))
        s.commit()
    t.join()
    with Session(eng) as s:
        assert {r.key for r in s.query(WebCache)} == {"a", "b"}


class FakeSearch:
    name = "tavily"

    def search(self, query, n):
        return [web.SearchHit(url="https://x.test/a", title="A", content="text")]


def test_cached_search_commits_so_no_lock_is_held_during_the_llm_call(tmp_path, caplog):
    eng = file_engine(tmp_path)
    with Session(eng) as s, caplog.at_level(logging.WARNING, logger="app.calls"):
        web.cached_search(FakeSearch(), "react hooks", s)
        with Session(eng) as other:  # committed: another connection sees it, no write lock left open
            assert other.query(WebCache).count() == 1
    assert any("Search call #" in r.getMessage() and "tavily" in r.getMessage() for r in caplog.records)


def test_sample_searches_are_not_counted(caplog):
    with caplog.at_level(logging.WARNING, logger="app.calls"):
        web.cached_search(type("S", (), {"name": "sample", "search": lambda self, q, n: []})(), "q", None)
    assert not any("Search call" in r.getMessage() for r in caplog.records)


def test_a_database_still_locked_after_the_timeout_is_a_503_not_a_500(api):
    from app.main import app
    client, _ = api

    def boom():
        raise OperationalError("UPDATE x", {}, Exception("database is locked"))

    app.add_api_route("/_test_busy", boom)
    try:
        r = client.get("/_test_busy")
    finally:
        app.router.routes = [x for x in app.router.routes if getattr(x, "path", "") != "/_test_busy"]
    assert r.status_code == 503 and r.headers["retry-after"] == "2" and "busy" in r.json()["detail"]


def test_counter_counts_per_day_and_resets():
    d1, d2 = date(2026, 12, 1), date(2026, 12, 2)
    assert counter.bump("llm", d1) == 1 and counter.bump("llm", d1) == 2 and counter.bump("search", d1) == 1
    assert counter.bump("llm", d2) == 1


def test_each_provider_request_logs_one_counted_line_without_content(monkeypatch, caplog):
    monkeypatch.setenv("A_KEY", "secret-key-a")
    llm._cooldown_until.clear()
    llm._last_call.clear()
    providers = [{"name": "a", "base_url": "https://a.test/v1", "key_env": "A_KEY", "model": "m"}]
    replies = iter(["not json", json.dumps({"role": "Chef"})])
    client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(
        200, json={"choices": [{"message": {"content": next(replies)}}]})))
    with caplog.at_level(logging.WARNING, logger="app.calls"):
        res = router.generate("goal_parse", router.messages("SYSTEM-PROMPT", "Goal: become a chef"),
                              curriculum.ParsedGoal, mode="live", providers=providers, client=client,
                              sleep=lambda _: None)
    assert res.data["role"] == "Chef"
    lines = [r.getMessage() for r in caplog.records if r.name == "app.calls"]
    assert len(lines) == 2  # the first answer and the repair: two real requests
    n1, n2 = (int(x.split("#")[1].split()[0]) for x in lines)
    assert n2 == n1 + 1
    assert all("goal_parse" in x and "a/m" in x and "200" in x for x in lines)
    assert not any("chef" in x.lower() or "SYSTEM-PROMPT" in x or "secret" in x for x in lines)


def _script():
    spec = importlib.util.spec_from_file_location("llm_trace_script", ROOT / "scripts" / "llm_trace.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_stats_groups_agent_runs_by_day_task_and_provider():
    run = dict(task="lesson_compose", provider="gemini", ok=True, fallback_used=False, latency_ms=2000,
               tokens_in=100, tokens_out=50, created_at=datetime(2026, 12, 9, 10))
    rows = _script().stats([run, {**run, "latency_ms": 4000},
                            {**run, "provider": "none", "ok": False, "fallback_used": True, "latency_ms": 0,
                             "tokens_in": 0, "tokens_out": 0},
                            {**run, "task": "goal_parse", "ok": False, "created_at": datetime(2026, 12, 10)}])
    assert [(r["day"], r["task"], r["provider"], r["calls"]) for r in rows] == [
        ("2026-12-09", "lesson_compose", "gemini", 2), ("2026-12-09", "lesson_compose", "none", 1),
        ("2026-12-10", "goal_parse", "gemini", 1)]
    assert rows[0]["avg_s"] == 3.0 and rows[0]["tokens_in"] == 200 and rows[0]["ok"] == 2
    assert rows[1]["fallback"] == 1 and rows[1]["failed"] == 0 and rows[2]["failed"] == 1
