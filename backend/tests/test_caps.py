"""Daily free-tier limits (llm/caps.py): configured caps, learned daily-quota 429s, reset times, usage page."""
from datetime import datetime, timedelta

import httpx
import pytest
from pydantic import BaseModel

from app import llm
from app.engine import usage
from app.llm import caps

NOW = datetime(2026, 12, 11, 5, 30)  # 05:30 UTC = 21:30 the day before in Pacific (-8)
A = {"name": "a", "base_url": "https://a.test/v1", "key_env": "A_KEY", "model": "m1", "fallback_models": ["m2"],
     "daily_caps": {"m1": 2}, "reset_utc_offset": 0, "min_interval": 0.001}
B = {"name": "b", "base_url": "https://b.test/v1", "key_env": "B_KEY", "model": "g1", "reset_utc_offset": -8,
     "min_interval": 0.001}


class Out(BaseModel):
    answer: int


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(caps, "now", lambda: NOW)
    monkeypatch.setenv("A_KEY", "ka")
    monkeypatch.setenv("B_KEY", "kb")
    llm._cooldown_until.clear()
    llm._last_call.clear()


def ok(req):
    return httpx.Response(200, json={"choices": [{"message": {"content": '{"answer": 1}'}}], "usage": {}})


def model_of(req) -> str:
    import json
    return json.loads(req.content)["model"]


def test_day_start_and_reset_per_offset():
    assert caps.day_start(A, NOW) == datetime(2026, 12, 11)
    assert caps.day_start(B, NOW) == datetime(2026, 12, 10, 8)  # Pacific midnight of Dec 10 = 08:00 UTC
    assert caps.next_reset(B, NOW) == datetime(2026, 12, 11, 8)
    assert caps.day_start(B, datetime(2026, 12, 11, 9)) == datetime(2026, 12, 11, 8)


def test_configured_cap_skips_the_model_without_a_request(monkeypatch):
    seen = []

    def handler(req):
        seen.append(model_of(req))
        return ok(req)
    for _ in range(3):
        with httpx.Client(transport=httpx.MockTransport(handler)) as c:
            data, by = llm.complete_json("s", "u", Out, providers=[A, B], client=c, sleep=lambda _: None, budget_s=30)
        assert data == {"answer": 1} and by == "a"
    assert seen == ["m1", "m1", "m2"]  # m1 reached its cap of 2: the third call went to its fallback m2
    assert [r["reached"] for r in caps.status([A])] == [True, False]


def test_daily_429_exhausts_until_the_reset_but_a_plain_429_only_cools_down(monkeypatch):
    calls = []

    def handler(req):
        calls.append(model_of(req))
        if model_of(req) == "g1":
            return httpx.Response(429, text='{"error": {"message": "Quota exceeded for GenerateRequestsPerDayPerProject"}}')
        return httpx.Response(429, text="Rate limit reached: requests per minute")
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        assert llm.complete_json("s", "u", Out, providers=[B, A], client=c, sleep=lambda _: None, budget_s=30)[0] is None
    assert caps.reached({**B, "slot": "b/g1"}) is True
    assert caps.reached({**A, "slot": "a/m1"}) is False  # per-minute 429: cooldown only, not the daily limit
    llm._cooldown_until.clear()  # a minute later
    calls.clear()
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        llm.complete_json("s", "u", Out, providers=[B, A], client=c, sleep=lambda _: None, budget_s=30)
    assert "g1" not in calls and calls[0] == "m1"
    monkeypatch.setattr(caps, "now", lambda: datetime(2026, 12, 11, 8, 1))  # after the Pacific reset
    assert caps.reached({**B, "slot": "b/g1"}) is False


def test_everything_capped_uses_the_template_without_any_request(monkeypatch):
    one = {**A, "fallback_models": [], "daily_caps": {"m1": 1}}
    with httpx.Client(transport=httpx.MockTransport(ok)) as c:
        llm.complete_json("s", "u", Out, providers=[one], client=c, sleep=lambda _: None, budget_s=30)

    def boom(req):
        raise AssertionError("no request may be sent")
    meta = {}
    with httpx.Client(transport=httpx.MockTransport(boom)) as c:
        data, by = llm.complete_json("s", "u", Out, providers=[one], client=c, sleep=lambda _: None, budget_s=30,
                                     meta=meta)
    assert (data, by, meta["error"]) == (None, "template", "daily_cap")


def test_restart_seeds_today_from_the_database(monkeypatch):
    seen = []

    def seed(provider, model, since):
        seen.append((provider, model, since))
        return {"m1": (2, False), "m2": (0, True)}.get(model, (0, False))
    monkeypatch.setattr(caps, "SEED", seed)
    rows = {r["model"]: r for r in caps.status([A])}
    assert rows["m1"]["used_today"] == 2 and rows["m1"]["reached"] and rows["m1"]["cap"] == 2
    assert rows["m2"]["exhausted"] and rows["m2"]["cap"] is None and rows["m2"]["resets_at"] == "2026-12-12T00:00:00Z"
    caps.status([A])
    assert len(seen) == 2  # seeded once per model per day
    monkeypatch.setattr(caps, "now", lambda: NOW + timedelta(days=1))
    caps.status([A])
    assert len(seen) == 4 and seen[-1][2] == datetime(2026, 12, 12)


def test_timeouts_are_not_counted():
    p = {**A, "model": "m1"}
    caps.add(p, "timeout")
    caps.add(p, "network")
    caps.add(p, "http_5xx")
    assert caps.status([A])[0]["used_today"] == 1


def test_usage_flags_capped_models_and_keeps_daily_429_out_of_rejected():
    rows = [{"provider": "b", "model": "g1", "outcome": "http_429_day", "status": 429, "latency_ms": 5,
             "created_at": NOW}]
    out = usage.requests_summary(rows, [{"provider": "b", "model": "g1", "reached": True}])
    assert out["by_model"][0]["flags"] == ["cap_reached"]  # not "rejected": a 429 is a limit, not a bad key


def test_usage_endpoint_lists_limits_for_providers_with_a_key(api, monkeypatch):
    from test_roadmap import login
    client, _ = api
    monkeypatch.setattr(llm, "load_providers", lambda path=None: [A, B])
    monkeypatch.delenv("B_KEY")
    limits = client.get("/usage", headers=login(client), params={"scope": "all"}).json()["limits"]
    assert [(x["provider"], x["model"], x["cap"]) for x in limits] == [("a", "m1", 2), ("a", "m2", None)]
