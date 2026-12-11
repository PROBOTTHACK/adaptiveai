"""M6: Assessment Agent (agents/assessment.py): lint, generate + blind verify, pools, banks."""
import json
import re

import pytest
from sqlalchemy import select

from app import llm
from app.agents import assessment
from app.llm import router
from app.models import AgentRun, NodeQuestionPool
from test_roadmap import provider_replying

TOPIC = {"key": "js_async", "title": "Promises & async/await", "summary": "Asynchronous JavaScript.",
         "subtopics": [{"key": "s0", "title": "The event loop"}, {"key": "s1", "title": "Promises"},
                       {"key": "s2", "title": "async/await"}]}
BAD_GEN = json.loads((router.FIXTURES_DIR / "bad" / "node_questions.json").read_text("utf-8"))


def fake(monkeypatch, verify=None, questions=None, calls=None):
    """complete_json fake: the first offered provider answers; records (task schema, user prompt, provider names)."""
    def complete(system, user, schema, **kw):
        names = [p["name"] for p in kw["providers"]]
        if calls is not None:
            calls.append((schema.__name__, user, names))
        kw["meta"].update(model="m1")
        if schema is assessment.NodeQuestionSet:
            return questions or router.load_fixture("node_questions"), names[0]
        n = len(re.findall(r"^Q\d+\.", user, re.M))
        return {"answers": verify(n) if verify else [0] * n}, names[0]

    monkeypatch.setattr(llm, "complete_json", complete)


def bankq(**kw):
    return {"id": "x", "subtopic": "s0", "question": "What does await do here?", "options": ["a", "b", "c", "d"],
            "correct_index": 1, "explanation": "Because.", **kw}


# --- lint ---

@pytest.mark.parametrize("bad,why", [
    (bankq(options=["a", "b", "c"]), "4 text options"), (bankq(options=["a", "A", "c", "d"]), "distinct"),
    (bankq(options=["a", "b", "c", "All of the above"]), "all/none"), (bankq(correct_index=4), "0-3"),
    (bankq(question="Why?"), "question length"), (bankq(explanation=" "), "explanation"),
    (bankq(subtopic="s9"), "unknown subtopic"), (bankq(options=["a", "b", "c", ""]), "length"),
])
def test_lint_rejects_bad_questions(bad, why):
    assert why in assessment.lint_question(bad, ["s0", "s1"])


def test_lint_drops_duplicate_stems_and_keeps_good_ones():
    good = bankq()
    dup = bankq(id="y", question="what does AWAIT do here")
    assert assessment.lint([good, dup, bankq(id="z", correct_index=9)], ["s0"]) == [good]


# --- generate + verify ---

def test_generated_questions_are_verified_blind_by_another_provider(monkeypatch):
    calls = []
    fake(monkeypatch, calls=calls)
    res = assessment.generate_pool(TOPIC, "beginner")
    assert res.source == "groq" and len(res.data) == 8 and "verified by gemini" in res.rationale
    assert {q["subtopic"] for q in res.data} == {"s0", "s1", "s2"}
    assert all(q["options"][q["correct_index"]].startswith("Right answer") for q in res.data)
    (gen_schema, gen_prompt, _), (ver_schema, ver_prompt, ver_providers) = calls
    assert gen_schema == "NodeQuestionSet" and "1. The event loop" in gen_prompt and "Promises & async" in gen_prompt
    assert ver_schema == "BlindAnswers" and "groq" not in ver_providers
    assert "Explanation" not in ver_prompt and "correct_index" not in ver_prompt
    assert sum(q["difficulty"] == "hard" for q in res.data) == 4 and "difficulty" not in ver_prompt  # M10a
    assert "at least 5 are hard" in gen_prompt


def test_blind_mismatches_are_dropped(monkeypatch):
    fake(monkeypatch, verify=lambda n: [0, 0, 1, 1, 0, 0, 0, 0])  # questions 3 and 4 disagree
    res = assessment.generate_pool(TOPIC, "beginner")
    assert len(res.data) == 6 and not {q["id"] for q in res.data} & {"js_async_g3", "js_async_g4"}


@pytest.mark.parametrize("verify,why", [
    (lambda n: [1] * n, "survived"),                  # the verifier disagrees with everything
    (lambda n: [0, 0, 1, 1, 1, 0, 0, 0], "survived"),  # 5 left < MIN_POOL
    (lambda n: [0] * (n - 1), "verification failed"),  # wrong length: nothing can be trusted
])
def test_too_little_verified_means_no_pool(monkeypatch, verify, why):
    fake(monkeypatch, verify=verify)
    res = assessment.generate_pool(TOPIC, "beginner")
    assert res.data is None and why in res.rationale


def test_a_pool_must_cover_every_subtopic(monkeypatch):
    qs = router.load_fixture("node_questions")
    for q in qs["questions"]:
        q["subtopic"] = 1
    fake(monkeypatch, questions=qs)
    assert assessment.generate_pool(TOPIC, "beginner").data is None


@pytest.mark.parametrize("case", BAD_GEN, ids=[c["why"] for c in BAD_GEN])
def test_bad_generator_output_gives_no_pool(monkeypatch, case):
    provider_replying(monkeypatch, lambda body: (200, case["output"]))
    assert assessment.generate_pool(TOPIC, "beginner").data is None


def test_always_failing_provider_stores_nothing_but_logs_runs(db, monkeypatch):
    provider_replying(monkeypatch, lambda body: (500, "down"))
    with router.log_to(db, None):
        assert assessment.warm_pool(db, "template:x", TOPIC, "beginner") == "failed"
    assert db.scalar(select(NodeQuestionPool)) is None
    assert [r.task for r in db.scalars(select(AgentRun))] == ["node_questions"]


def test_warm_pool_stores_once_and_logs_both_steps(db, monkeypatch):
    fake(monkeypatch)
    with router.log_to(db, None):
        assert assessment.warm_pool(db, "cur:1", TOPIC, "beginner") == "groq"
        assert assessment.warm_pool(db, "cur:1", TOPIC, "beginner") == "cached"
    row = db.scalar(select(NodeQuestionPool))
    assert (row.served_by, row.verified_by, len(row.questions)) == ("groq", "gemini", 8)
    assert [(r.task, r.provider) for r in db.scalars(select(AgentRun))] == [("node_questions", "groq"),
                                                                           ("node_verify", "gemini")]


# --- pools and banks ---

def test_pool_order_is_stored_then_bank_then_none(db):
    assert assessment.pool_for(db, "template:fullstack_mern", "fullstack_mern", "js_async", "beginner")[1] == \
        "bank:fullstack_mern"
    assert assessment.pool_for(db, "cur:5", None, "js_async", "beginner") == ([], "none")
    db.add(NodeQuestionPool(scope="cur:5", node_key="js_async", level="beginner", questions=[bankq()],
                            served_by="groq", verified_by="mistral"))
    db.flush()
    assert assessment.pool_for(db, "cur:5", None, "js_async", "beginner") == ([bankq()], "groq")


@pytest.mark.parametrize("template", ["fullstack_mern", "ai_engineer"])
def test_banks_pass_the_lint(template):
    from app import role_templates
    for n in role_templates.role_plan(template)["nodes"]:
        if n.get("kind") == "project":
            continue
        keys = [f"s{i}" for i in range(len(n["subtopics"]))]
        qs = assessment.bank_for(template, n["key"])
        assert len(assessment.lint(qs, keys)) == len(qs) >= 5 and {q["subtopic"] for q in qs} == set(keys)


def test_lint_rejects_an_unknown_difficulty():
    assert assessment.lint_question(bankq(difficulty="hard"), ["s0"]) is None
    assert "difficulty" in assessment.lint_question(bankq(difficulty="brutal"), ["s0"])
