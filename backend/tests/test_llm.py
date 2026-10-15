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
