"""M8a: Path Controller agent (agents/path_controller.py): AI root cause, validated by Python, with fallback."""
import json

import pytest
from sqlalchemy import select

from app import llm
from app.agents import path_controller
from app.engine import path_control as rules
from app.llm import router
from app.models import AgentRun
from test_roadmap import provider_replying

TOPIC = {"key": "js_fetch", "title": "Fetch API",
         "subtopics": [{"key": "s0", "title": "Requests"}, {"key": "s1", "title": "Responses"}]}
CANDS = rules.candidates(TOPIC, ["js_async"], {"js_async": "Promises & async/await"}, ["s1"])
FALLBACK = [{"ref": "node:js_async", "kind": "prereq", "title": "Promises & async/await", "node_key": "js_async",
             "subtopic_key": None, "why": "heuristic"}]
WRONG = ["What does fetch return when the server answers 404?"]
BAD = json.loads((router.FIXTURES_DIR / "bad" / "root_cause.json").read_text("utf-8"))


def diagnose(mode="live"):
    return path_controller.diagnose(TOPIC, {"s0": 1.0, "s1": 0.0}, WRONG, CANDS, "beginner", FALLBACK, mode=mode)


def fake(monkeypatch, reply=None, calls=None):
    def complete(system, user, schema, **kw):
        if calls is not None:
            calls.append(user)
        kw["meta"].update(model="m1")
        return reply or router.load_fixture("root_cause"), "groq"
    monkeypatch.setattr(llm, "complete_json", complete)


def test_mock_mode_uses_the_heuristic_without_a_call(monkeypatch):
    calls = []
    fake(monkeypatch, calls=calls)
    res = diagnose("mock")
    assert res.source == "heuristic" and res.data["items"] == FALLBACK and not calls


def test_live_proposal_is_validated(monkeypatch):
    calls = []
    fake(monkeypatch, calls=calls)
    res = diagnose()
    assert res.source == "groq" and [i["ref"] for i in res.data["items"]] == ["new:event_loop_basics", "node:js_async"]
    assert res.data["learner_note"].startswith("You are close")
    prompt = calls[0]
    assert "- node:js_async: Promises & async/await" in prompt and "- sub:js_fetch:s1: Responses" in prompt
    assert WRONG[0] in prompt and "Learner level: beginner" in prompt
    assert "correct" not in prompt.lower().replace("correct_index", "")  # no answer keys


def test_a_ref_outside_the_candidates_falls_back(monkeypatch):
    fake(monkeypatch, reply={"root_causes": [{"ref": "node:html_basics", "why": "not a candidate"}]})
    assert diagnose().source == "heuristic"


@pytest.mark.parametrize("case", BAD, ids=[c["why"] for c in BAD])
def test_bad_output_falls_back(monkeypatch, case):
    provider_replying(monkeypatch, lambda body: (200, case["output"]))
    res = diagnose()
    assert res.source == "heuristic" and res.data["items"] == FALLBACK


def test_always_failing_provider_falls_back_and_logs_a_run(db, monkeypatch):
    provider_replying(monkeypatch, lambda body: (500, "down"))
    with router.log_to(db, None):
        res = diagnose()
    assert res.source == "heuristic"
    assert [(r.task, r.agent, r.ok) for r in db.scalars(select(AgentRun))] == [("root_cause", "path_controller", False)]


def test_no_candidates_means_no_call(monkeypatch):
    calls = []
    fake(monkeypatch, calls=calls)
    res = path_controller.diagnose(TOPIC, {}, [], {}, "beginner", [], mode="live")
    assert res.data["items"] == [] and not calls
