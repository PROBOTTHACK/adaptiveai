"""llm.py with a fake httpx transport (no network)."""
import json

import httpx
import pytest

from app import llm
from app.models import ModuleContent

PROVIDERS = [{"name": "a", "base_url": "https://a.test/v1", "key_env": "A_KEY", "model": "m"},
             {"name": "b", "base_url": "https://b.test/v1", "key_env": "B_KEY", "model": "m"}]
GOOD = {"title": "Fetch", "summary": "word " * 180, "key_points": ["x", "y", "z"],
        "snippets": [{"language": "js", "title": "t", "code": "fetch(u)", "explanation": "e"}],
        "practice": {"title": "p", "description": "d", "steps": ["s"]}}


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setenv("A_KEY", "ka")
    monkeypatch.setenv("B_KEY", "kb")
    llm._cooldown_until.clear()
    llm._last_call.clear()


def fake(responses: dict[str, list]):
    """Per-host queue of (status, content) replies; records calls."""
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.host)
        status, content = responses[req.url.host].pop(0)
        return httpx.Response(status, json={"choices": [{"message": {"content": content}}]})

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def gen(client):
    return llm.generate_lesson("js_fetch", PROVIDERS, client, sleep=lambda s: None)


def test_429_falls_back_to_next_provider_and_cools_down():
    client, calls = fake({"a.test": [(429, "")], "b.test": [(200, json.dumps(GOOD)), (200, json.dumps(GOOD))]})
    lesson, by = gen(client)
    assert by == "b" and lesson["title"] == "Fetch"
    _, by = gen(client)  # 'a' is cooling down -> straight to 'b'
    assert by == "b" and calls == ["a.test", "b.test", "b.test"]


def test_invalid_json_repaired_once_then_next():
    client, calls = fake({"a.test": [(200, "not json"), (200, '{"title": "x"}')],
                          "b.test": [(200, "```json\n" + json.dumps(GOOD) + "\n```")]})
    lesson, by = gen(client)
    assert by == "b" and calls == ["a.test", "a.test", "b.test"]


def test_repair_succeeds_on_same_provider():
    client, calls = fake({"a.test": [(200, "{bad"), (200, json.dumps(GOOD))]})
    assert gen(client)[1] == "a" and calls == ["a.test", "a.test"]


def test_all_fail_returns_template(monkeypatch):
    client, _ = fake({"a.test": [(500, "")], "b.test": [(200, "nope"), (200, "nope")]})
    lesson, by = gen(client)
    assert by == "template" and lesson == llm.template_lesson("js_fetch")
    monkeypatch.delenv("A_KEY")
    monkeypatch.delenv("B_KEY")
    assert gen(fake({})[0])[1] == "template"  # no keys -> no calls


def test_mock_never_calls_network_and_live_caches(db, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used in mock mode")

    monkeypatch.setattr(llm, "generate_lesson", boom)
    lesson, by = llm.get_lesson(db, "js_fetch")
    assert by == "mock" and llm.Lesson.model_validate(lesson)
    assert db.get(ModuleContent, "js_fetch") is None

    monkeypatch.setattr(llm, "generate_lesson", lambda cid: (GOOD, "a"))
    assert llm.get_lesson(db, "js_fetch", mode="live") == (GOOD, "a")
    monkeypatch.setattr(llm, "generate_lesson", boom)
    assert llm.get_lesson(db, "js_fetch", mode="live") == (GOOD, "a")  # served from cache


def test_parse_json_strips_fences_and_prose():
    assert llm.parse_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}


def raising(first_host_error: Exception):
    """'a' raises the given transport error; 'b' answers with a good lesson. Records hosts."""
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.host)
        if req.url.host == "a.test":
            raise first_host_error
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(GOOD)}}]})

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


@pytest.mark.parametrize("error", [httpx.ReadTimeout("slow"), httpx.ConnectError("refused")], ids=["timeout", "network"])
def test_timeout_or_network_error_cools_down_and_falls_back(error):
    client, calls = raising(error)
    assert gen(client)[1] == "b"
    assert gen(client)[1] == "b"  # 'a' is cooling down: not retried
    assert calls == ["a.test", "b.test", "b.test"]


def test_provider_without_key_is_skipped(monkeypatch):
    monkeypatch.delenv("A_KEY")
    client, calls = fake({"b.test": [(200, json.dumps(GOOD))]})
    assert gen(client)[1] == "b" and calls == ["b.test"]


def test_budget_caps_total_time_and_per_call_timeout():
    now = [0.0]
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.url.host, req.extensions["timeout"]["read"]))
        now[0] += 50  # every call "takes" 50s
        return httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    lesson, by = llm.generate_lesson("js_fetch", PROVIDERS, client, sleep=lambda s: None, clock=lambda: now[0])
    assert by == "template" and lesson == llm.template_lesson("js_fetch")
    # first call: min(60, 90); repair: min(60, 40); then the 90s budget is gone -> 'b' is never called
    assert seen == [("a.test", 60.0), ("a.test", 40.0)]


def test_own_client_is_closed_on_success_and_on_crash(monkeypatch):
    def handler(req):
        if req.url.host == "a.test":
            raise RuntimeError("unexpected crash")
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(GOOD)}}]})

    made = []
    real = httpx.Client

    def factory(*a, **k):
        made.append(real(transport=httpx.MockTransport(handler)))
        return made[-1]

    monkeypatch.setattr(llm.httpx, "Client", factory)
    monkeypatch.delenv("A_KEY")
    assert llm.generate_lesson("js_fetch", PROVIDERS, sleep=lambda s: None)[1] == "b"
    monkeypatch.setenv("A_KEY", "ka")
    with pytest.raises(RuntimeError):
        llm.generate_lesson("js_fetch", PROVIDERS, sleep=lambda s: None)
    assert len(made) == 2 and all(c.is_closed for c in made)


def test_passed_in_client_is_left_open():
    client, _ = fake({"a.test": [(200, json.dumps(GOOD))]})
    gen(client)
    assert not client.is_closed


def test_crash_in_live_generation_serves_uncached_template(db, monkeypatch):
    def crash(cid):
        raise RuntimeError("provider SDK blew up")

    monkeypatch.setattr(llm, "generate_lesson", crash)
    assert llm.get_lesson(db, "js_fetch", mode="live") == (llm.template_lesson("js_fetch"), "template")
    assert db.get(ModuleContent, "js_fetch") is None


def test_providers_yaml_matches_env_example():
    providers = llm.load_providers()
    env_example = (llm.PROVIDERS_FILE.parents[1] / ".env.example").read_text(encoding="utf-8")
    env_keys = {line.split("=", 1)[0].strip() for line in env_example.splitlines() if "=" in line}
    assert [p["name"] for p in providers] == ["groq", "gemini"]  # mistral (401) and openrouter (expired) disabled 2026-12-10
    for p in providers:
        assert {"name", "base_url", "key_env", "model"} <= set(p) <= {"name", "base_url", "key_env", "model",
                                                                     "fallback_models", "min_interval",
                                                                     "daily_caps", "reset_utc_offset"}
        assert p["base_url"].startswith("https://") and not p["base_url"].endswith("/chat/completions")
        assert p["key_env"] in env_keys and p["model"]
        assert all(isinstance(m, str) and m for m in p.get("fallback_models", []))
        assert float(p.get("min_interval", 1)) > 0


def model_fake(responses: dict[str, list]):
    """Per-(host, model) queue of (status, content) replies; records (host, model)."""
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        key = (req.url.host, json.loads(req.content)["model"])
        calls.append(key)
        status, content = responses[key].pop(0)
        return httpx.Response(status, json={"choices": [{"message": {"content": content}}]})

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


FALLBACK = [{**PROVIDERS[0], "fallback_models": ["m2", "m3"]}, PROVIDERS[1]]


def test_fallback_models_are_tried_on_the_same_provider_before_the_next():
    client, calls = model_fake({("a.test", "m"): [(429, "")], ("a.test", "m2"): [(404, "")],
                                ("a.test", "m3"): [(200, json.dumps(GOOD))]})
    assert llm.generate_lesson("js_fetch", FALLBACK, client, sleep=lambda s: None)[1] == "a"
    assert calls == [("a.test", "m"), ("a.test", "m2"), ("a.test", "m3")]


def test_cooldown_is_per_model():
    client, calls = model_fake({("a.test", "m"): [(429, "")], ("a.test", "m2"): [(200, json.dumps(GOOD))] * 2,
                                ("a.test", "m3"): []})
    llm.generate_lesson("js_fetch", FALLBACK, client, sleep=lambda s: None)
    llm.generate_lesson("js_fetch", FALLBACK, client, sleep=lambda s: None)  # 'm' cooling down, 'm2' still fine
    assert calls == [("a.test", "m"), ("a.test", "m2"), ("a.test", "m2")]


def test_min_interval_is_per_provider():
    now = [100.0]
    slept = []

    def sleep(s):
        slept.append(round(s, 2))
        now[0] += s

    providers = [{**PROVIDERS[0], "min_interval": 4.0}, {**PROVIDERS[1], "min_interval": 1.1}]
    client, _ = fake({"a.test": [(500, ""), (200, json.dumps(GOOD))], "b.test": [(200, json.dumps(GOOD))] * 2})
    llm.generate_lesson("js_fetch", providers, client, sleep=sleep, clock=lambda: now[0])  # a fails, b answers
    now[0] += 0.5
    llm.generate_lesson("js_fetch", providers, client, sleep=sleep, clock=lambda: now[0])  # a cooling down -> b
    assert slept == [0.6]  # first requests never wait; b's second waits 1.1 - 0.5 (a's 4s gap is not shared)
