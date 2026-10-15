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
    assert [p["name"] for p in providers] == ["groq", "gemini", "openrouter", "mistral"]
    for p in providers:
        assert set(p) == {"name", "base_url", "key_env", "model"} and p["base_url"].startswith("https://")
        assert p["key_env"] in env_keys and p["model"]
