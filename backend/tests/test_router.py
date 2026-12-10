"""M2: llm/router.py task routing, fixtures, fallbacks and agent_runs (no network: fake httpx transports)."""
import json
import threading

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app import config, llm, planner, questions
from app.agents import AgentResult, assessment, content, curriculum, deepdive, intent, monitor, path_controller, replanner
from app.llm import router
from app.models import AgentRun, QuestionPool
from conftest import api_goal

SCHEMAS = {"lesson": llm.Lesson, "path_plan": planner.PathPlan, "path_review": planner.ReviewPick,
           "question_generate": questions.QuestionSet, "question_verify": questions.BlindAnswer,
           "goal_parse": curriculum.ParsedGoal, "skill_synthesis": curriculum.CurriculumPlan,
           "node_questions": assessment.NodeQuestionSet, "node_verify": assessment.BlindAnswers,
           "node_syllabus": deepdive.SyllabusPlan, "lesson_compose": content.ComposedLesson,
           "root_cause": path_controller.RootCauses, "coach_note": monitor.CoachNote,
           "replan_order": replanner.ReplanOrder, "intent_route": intent.IntentProposal}
BAD = [(task, case["why"], case["output"])
       for task in SCHEMAS for case in json.loads((router.FIXTURES_DIR / "bad" / f"{task}.json").read_text("utf-8"))]
MSGS = router.messages("system", "user")
FAKE = [{"name": "a", "base_url": "https://a.test/v1", "key_env": "A_KEY", "model": "m"},
        {"name": "b", "base_url": "https://b.test/v1", "key_env": "B_KEY", "model": "m"}]


@pytest.fixture(autouse=True)
def fresh_router_state(monkeypatch):
    llm._cooldown_until.clear()
    llm._last_call.clear()
    monkeypatch.setenv("A_KEY", "ka")
    monkeypatch.setenv("B_KEY", "kb")


def reply(content: str, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json={"choices": [{"message": {"content": content}}],
                                        "usage": {"prompt_tokens": 7, "completion_tokens": 3}})


def transport(handler):
    calls = []

    def wrapped(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.host)
        return handler(req)

    return httpx.Client(transport=httpx.MockTransport(wrapped)), calls


def runs(db) -> list[AgentRun]:
    db.flush()
    return list(db.scalars(select(AgentRun).order_by(AgentRun.id)))


def no_sleep(_):
    pass


# --- profiles and fixtures ---

def test_every_task_has_a_profile_a_valid_fixture_and_bad_fixtures():
    conf = router.load_tasks()
    assert set(conf["tasks"]) == set(SCHEMAS) and int(conf["max_concurrency"]) >= 1
    names = {p["name"] for p in llm.load_providers()}
    for task, schema in SCHEMAS.items():
        prof = router.profile(task)
        assert set(prof["prefer"]) <= names and prof["budget_s"] > 0 and 0 <= prof["temperature"] <= 1
        schema.model_validate(router.load_fixture(task))
        assert any(t == task for t, _, _ in BAD)


def test_lite_tasks_keep_their_budgets_and_provider_order():
    order = [p["name"] for p in llm.load_providers()]
    for task in ("lesson", "path_plan", "path_review", "question_generate"):
        assert router.profile(task)["prefer"] == order
    assert (llm.LESSON_BUDGET_S, config.PLAN_BUDGET_S, config.REVIEW_BUDGET_S, config.QUESTION_BUDGET_S) == \
        (90.0, 45.0, 12.0, 90.0)


def test_unknown_task_is_rejected():
    with pytest.raises(ValueError):
        router.generate("nope", MSGS, planner.PathPlan, mode="mock")


@pytest.mark.parametrize("task,why,output", BAD, ids=[f"{t}-{w}" for t, w, _ in BAD])
def test_validator_rejects_bad_output(task, why, output):
    with pytest.raises((ValueError, ValidationError)):
        SCHEMAS[task].model_validate(llm.parse_json(output))


@pytest.mark.parametrize("task", list(SCHEMAS))
def test_bad_output_is_repaired_once_then_falls_back(db, task):
    outputs = [o for t, _, o in BAD if t == task]
    client, calls = transport(lambda req: reply(outputs[(len(calls) - 1) % len(outputs)]))
    res = router.generate(task, MSGS, SCHEMAS[task], mode="live", providers=FAKE, client=client, sleep=no_sleep,
                          generator="x", fallback=lambda: "FALLBACK", db=db)
    assert res == AgentResult("FALLBACK", "template")
    assert calls == ["a.test", "a.test", "b.test", "b.test"]  # first try + one repair per provider
    [run] = runs(db)
    assert (run.task, run.provider, run.ok, run.fallback_used, run.error) == (task, "none", False, True, "invalid:b/m")
    assert run.tokens_in == 28 and run.tokens_out == 12


# --- mock mode ---

def test_mock_mode_serves_the_task_fixture_without_network(db, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used in mock mode")

    monkeypatch.setattr(llm, "complete_json", boom)
    monkeypatch.setattr(llm.httpx, "Client", boom)
    res = router.generate("path_plan", MSGS, planner.PathPlan, db=db, goal_id=None)  # LLM_MODE=mock in tests
    fixture = router.load_fixture("path_plan")
    assert res == AgentResult(fixture, "mock", fixture["rationale"]) and not res.from_llm
    [run] = runs(db)
    assert (run.provider, run.ok, run.fallback_used, run.error) == ("mock", True, False, None)


def test_mock_mode_with_a_broken_fixture_uses_the_fallback(db, monkeypatch):
    monkeypatch.setattr(router, "load_fixture", lambda task: {"concepts": []})
    res = router.generate("path_plan", MSGS, planner.PathPlan, db=db, fallback=lambda: {"standard": True})
    assert res == AgentResult({"standard": True}, "template")
    assert runs(db)[0].error == "bad_fixture:ValidationError"


# --- live mode: fallback, acceptance, verify rule, budgets, concurrency ---

def test_always_failing_provider_every_feature_falls_back_and_logs(db, monkeypatch):
    """Contract test: a provider that always fails -> each Lite feature serves its deterministic fallback."""
    monkeypatch.setattr(llm, "load_providers", lambda path=None: [FAKE[0]])
    real = httpx.Client
    monkeypatch.setattr(llm.httpx, "Client",
                        lambda *a, **k: real(transport=httpx.MockTransport(lambda r: reply("upstream secret", 500))))
    assert llm.get_lesson(db, "js_fetch", mode="live") == (llm.template_lesson("js_fetch"), "template")
    with router.log_to(db):
        assert planner.propose_path("mern", {}, {}, ["node_basics"], mode="live") is None
        assert planner.propose_review("node_basics", ["js_async"], {}, mode="live") is None
    assert questions.warm_pool(db, "node_basics", "beginner", mode="live") == "template"
    assert db.get(QuestionPool, ("node_basics", "beginner")) is None
    logged = runs(db)
    assert [r.task for r in logged] == ["lesson", "path_plan", "path_review", "question_generate"]
    assert all(not r.ok and r.fallback_used for r in logged)
    assert [r.error for r in logged] == ["http_5xx:a/m"] + ["cooldown"] * 3  # the model cools down after a 5xx
    assert not any("secret" in (r.error or "") for r in logged)  # provider messages are never stored or shown


@pytest.mark.parametrize("how", ["no key", "always down"])
def test_provider_one_disabled_task_still_succeeds_via_fallback(db, monkeypatch, how):
    """FULL_SPEC M2 acceptance, with the real providers.yaml and task profiles."""
    providers = llm.load_providers()
    for p in providers:
        monkeypatch.setenv(p["key_env"], "k")
    if how == "no key":
        monkeypatch.delenv(providers[0]["key_env"])
    plan = json.dumps(router.load_fixture("path_plan"))
    first_host = httpx.URL(providers[0]["base_url"]).host
    client, calls = transport(lambda req: reply("", 503) if req.url.host == first_host else reply(plan))
    res = router.generate("path_plan", MSGS, planner.PathPlan, mode="live", client=client, sleep=no_sleep, db=db)
    assert res.source == providers[1]["name"] and res.data == router.load_fixture("path_plan")
    n_models = 1 + len(providers[0].get("fallback_models", []))
    assert calls == ([first_host] * n_models if how == "always down" else []) + [httpx.URL(providers[1]["base_url"]).host]
    [run] = runs(db)
    assert (run.provider, run.model, run.ok, run.fallback_used) == (providers[1]["name"], providers[1]["model"], True, False)


def test_question_verify_never_uses_the_generators_provider(db):
    client, calls = transport(lambda req: reply('{"answer_index": 2}'))
    res = router.generate("question_verify", MSGS, questions.BlindAnswer, mode="live", providers=FAKE, client=client,
                          sleep=no_sleep, generator="a", db=db)
    assert (res.data, res.source, calls) == ({"answer_index": 2}, "b", ["b.test"])
    res = router.generate("question_verify", MSGS, questions.BlindAnswer, mode="live", providers=FAKE[:1],
                          client=client, sleep=no_sleep, generator="a", db=db)
    assert res == AgentResult(None, "template") and calls == ["b.test"]  # only the generator has a key: unverified
    with pytest.raises(ValueError):
        router.generate("question_verify", MSGS, questions.BlindAnswer, mode="live", providers=FAKE)


def test_profile_order_puts_preferred_providers_first(monkeypatch):
    providers = llm.load_providers()
    for p in providers:
        monkeypatch.setenv(p["key_env"], "k")
    client, calls = transport(lambda req: reply('{"answer_index": 1}'))
    router.generate("question_verify", MSGS, questions.BlindAnswer, mode="live", client=client, sleep=no_sleep,
                    generator="groq")
    assert calls == [httpx.URL(next(p for p in providers if p["name"] == "gemini")["base_url"]).host]
    four = [*providers, {"name": "extra", "base_url": "https://x.test/v1", "key_env": "X_KEY", "model": "m"}]
    assert [p["name"] for p in router.order_providers(four, ["extra"], {"gemini"})] == ["extra", "groq"]


def test_profile_sets_budget_and_temperature(monkeypatch):
    seen = {}

    def fake(system, user, model, **kw):
        seen.update(kw, system=system, user=user)
        return {"answer_index": 0}, "b"

    monkeypatch.setattr(llm, "complete_json", fake)
    router.generate("question_verify", MSGS, questions.BlindAnswer, mode="live", providers=FAKE, generator="a")
    assert (seen["budget_s"], seen["temperature"], seen["system"], seen["user"]) == (30.0, 0.0, "system", "user")
    assert [p["name"] for p in seen["providers"]] == ["b"]


def test_crash_is_logged_and_reraised(db, monkeypatch):
    def crash(*a, **k):
        raise RuntimeError("sdk blew up with details")

    monkeypatch.setattr(llm, "complete_json", crash)
    with pytest.raises(RuntimeError):
        router.generate("path_review", MSGS, planner.ReviewPick, mode="live", db=db)
    [run] = runs(db)
    assert (run.ok, run.fallback_used, run.error) == (False, True, "crash:RuntimeError")


def test_global_concurrency_cap(db, monkeypatch):
    monkeypatch.setattr(router, "_slots", threading.BoundedSemaphore(1))
    entered, release = threading.Event(), threading.Event()

    def slow(*a, **k):
        entered.set()
        release.wait(5)
        return {"review": []}, "a"

    monkeypatch.setattr(llm, "complete_json", slow)
    holder = threading.Thread(target=router.generate, args=("path_review", MSGS, planner.ReviewPick),
                              kwargs={"mode": "live", "providers": FAKE})
    holder.start()
    assert entered.wait(5)
    res = router.generate("path_review", MSGS, planner.ReviewPick, mode="live", providers=FAKE, budget_s=0.2, db=db)
    release.set()
    holder.join(5)
    assert res == AgentResult(None, "template") and runs(db)[0].error == "busy"
    assert router.generate("path_review", MSGS, planner.ReviewPick, mode="live", providers=FAKE).data == {"review": []}


# --- every call through the app writes a row ---

def test_every_llm_call_in_the_app_writes_an_agent_runs_row(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")

    def fake(system, user, model, **kw):
        kw["meta"].update(model="m1", tokens_in=11, tokens_out=5)
        task = next(t for t, s in SCHEMAS.items() if s is model)
        data = {"concepts": ["node_basics"], "rationale": "r"} if task == "path_plan" else router.load_fixture(task)
        return data, "groq"

    monkeypatch.setattr(llm, "complete_json", fake)
    h, goal_id, items = api_goal(client, "mern", known=())
    assert client.get(f"/items/{items[0]['id']}/module", headers=h).status_code == 200  # lesson + pool (background)
    with make() as s:
        logged = list(s.scalars(select(AgentRun).order_by(AgentRun.id)))
    assert [(r.task, r.agent) for r in logged] == [("path_plan", "planner"), ("lesson", "lesson"),
                                                   ("question_generate", "questions")]
    assert logged[0].goal_id == goal_id
    assert all((r.provider, r.model, r.tokens_in, r.tokens_out, r.ok) == ("groq", "m1", 11, 5, True) for r in logged)
