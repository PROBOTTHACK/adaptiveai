"""Role packs: the AI's design for a role without a hand-written template is saved in `app/data` formats (template,
question bank, sources) and reused for that role, in any mode; verified questions are appended over time."""
import json
from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import config, llm, role_packs
from app.agents import assessment, curriculum
from app.llm import router
from app.models import Curriculum, Goal
from test_roadmap import fake_llm, login, roadmap

TODAY = date(2026, 12, 9)
PROFILE = {"level": "beginner", "background": "BACKGROUND-SECRET", "aims": "AIMS-SECRET"}


def live_build(monkeypatch, text, role="Data Scientist", calls=None):
    fake_llm(monkeypatch, parse={"role": role, "horizon_weeks": None}, sent=[] if calls is None else calls)
    return curriculum.run(text, 10, profile=PROFILE, mode="live", today=TODAY)


def synth_calls(sent):
    return [p for p in sent if p.startswith(curriculum.SYNTH_SYSTEM)]


def pack_text(name="data_scientist"):
    return "".join(f.read_text(encoding="utf-8") for f in (role_packs.folder() / name).glob("*.json"))


def test_first_live_build_creates_a_pack_and_the_next_reuses_it(monkeypatch):
    sent = []
    first = live_build(monkeypatch, "I want to learn data science in 3 months", calls=sent)
    assert first.source == "gemini" and first.data["parsed"]["learned"] == "data_scientist"
    assert len(synth_calls(sent)) == 1
    d = role_packs.folder() / "data_scientist"
    assert {f.name for f in d.iterdir()} == {"template.json", "bank.json", "sources.json"}
    t = json.loads((d / "template.json").read_text(encoding="utf-8"))
    assert t["role"] == "Data Scientist" and t["provider"] == "gemini" and t["uses"] == 0
    for private in ("3 months", "BACKGROUND-SECRET", "AIMS-SECRET", router.load_fixture("skill_synthesis")["rationale"]):
        assert private not in pack_text()

    sent.clear()
    again = live_build(monkeypatch, "data scientist in 6 months", calls=sent)
    assert again.source == "learned:data_scientist" and synth_calls(sent) == []
    assert again.data["parsed"]["horizon_weeks"] == 26 and first.data["parsed"]["horizon_weeks"] == 13
    assert role_packs.find("data science")["uses"] == 1


def test_mock_mode_uses_the_pack_and_hand_added_aliases(monkeypatch):
    live_build(monkeypatch, "data scientist in 3 months")
    with pytest.raises(ValueError, match="Try one of"):
        curriculum.precheck("I want to be a pastry chef", mode="mock", today=TODAY)
    curriculum.precheck("I want to learn data science in 2 months", mode="mock", today=TODAY)
    res = curriculum.run("I want to learn data science in 2 months", 10, mode="mock", today=TODAY)
    assert res.source == "learned:data_scientist"
    path = role_packs.folder() / "data_scientist" / "template.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "aliases": ["ML researcher"]}),
                    encoding="utf-8")
    assert role_packs.find("ml researchers")["name"] == "data_scientist"


def test_pack_sources_ground_later_builds_without_a_search_key(monkeypatch):
    live_build(monkeypatch, "data scientist in 3 months")
    sources = role_packs.folder() / "data_scientist" / "sources.json"
    sources.write_text(json.dumps({"sources": [{"url": "https://example.com/ds", "title": "DS roadmap",
                                                "content": "python statistics pandas sql"}]}), encoding="utf-8")
    res = curriculum.run("data science in 3 months", 10, mode="mock", today=TODAY)
    assert res.data["evidence_kind"] == "sample" and res.data["sources"][0]["url"] == "https://example.com/ds"


def test_templates_are_never_overwritten_and_broken_packs_are_skipped(monkeypatch):
    live_build(monkeypatch, "data scientist in 3 months")
    before = pack_text()
    assert role_packs.create("Data Scientists", router.load_fixture("skill_synthesis"), "groq") is None
    assert pack_text() == before
    (role_packs.folder() / "broken").mkdir()
    (role_packs.folder() / "broken" / "template.json").write_text("{not json", encoding="utf-8")
    (role_packs.folder() / "baker").mkdir()
    (role_packs.folder() / "baker" / "template.json").write_text(json.dumps({"role": "Baker", "nodes": []}),
                                                                  encoding="utf-8")
    assert set(role_packs.load_all()) == {"data_scientist"} and role_packs.find("Baker") is None


def test_old_learned_template_files_are_moved_into_packs(monkeypatch):
    live_build(monkeypatch, "data scientist in 3 months")
    t = role_packs.load_all()["data_scientist"]
    legacy = role_packs.folder().parent / "learned_templates"
    legacy.mkdir()
    (legacy / "ux_designer.json").write_text(json.dumps({**t, "name": "ux_designer", "role": "UX Designer"}),
                                             encoding="utf-8")
    assert role_packs.find("UX designer")["name"] == "ux_designer" and not legacy.exists()


def test_role_keys_match_spellings_not_other_roles():
    k = role_packs.role_key
    assert k("Data Scientist") == k("data science") == k("Data Scientists") == k("a senior data scientist")
    assert k("Data Analyst") != k("Data Scientist") and k("") == ""


def test_template_roles_get_no_pack_and_unusable_plans_are_not_saved(monkeypatch):
    live_build(monkeypatch, "become an AI engineer in 3 months", role="AI Engineer")

    def fake(system, user, model, **kw):
        if model is curriculum.ParsedGoal:
            return {"role": "Data Scientist", "horizon_weeks": None}, "groq"
        kw["meta"]["error"] = "timeout:groq/m"
        return None, "template"

    monkeypatch.setattr(llm, "complete_json", fake)
    with pytest.raises(ValueError, match=r"Our AI planner couldn't design a roadmap for \"Data Scientist\".*took too long"):
        curriculum.run("data scientist in 3 months", 10, mode="live", today=TODAY)
    assert role_packs.load_all() == {}


def test_verified_questions_are_appended_once_and_feed_the_bank(monkeypatch):
    live_build(monkeypatch, "data scientist in 3 months")
    q = {"id": "x_g1", "subtopic": "s1", "question": "What does a p-value measure?", "options": ["a", "b", "c", "d"],
         "correct_index": 1, "explanation": "because", "extra": "dropped"}
    assert role_packs.add_questions("data_scientist", "stats", [q, {**q, "id": "x_g2"}]) == 1
    assert role_packs.add_questions("data_scientist", "stats", [{**q, "question": "what does a P-value measure"}]) == 0
    [saved] = role_packs.bank("data_scientist")["stats"]
    assert saved["id"] == "stats_p1" and "extra" not in saved
    assert assessment.bank_for("learned:data_scientist", "stats") == []  # M10b: 1 question is not a usable set
    assert role_packs.add_questions("no_such_pack", "stats", [q]) == 0


def test_a_live_pool_for_a_learned_roadmap_is_appended_to_its_pack(db, monkeypatch):
    live_build(monkeypatch, "data scientist in 3 months")
    good = [{"id": f"k_g{i}", "subtopic": "s1", "question": f"Question {i}?", "options": ["a", "b", "c", "d"],
             "correct_index": 0, "explanation": "e"} for i in range(6)]
    monkeypatch.setattr(assessment, "generate_pool", lambda node, level: assessment.AgentResult(good, "groq", "6 of 6 verified by mistral"))
    node = {"key": "stats", "title": "Stats", "subtopics": [{"key": "s1", "title": "Tests"}]}
    assert assessment.warm_pool(db, "learned:data_scientist", node, "beginner") == "groq"
    assert len(role_packs.bank("data_scientist")["stats"]) == 6
    monkeypatch.setattr(assessment, "generate_pool", lambda node, level: assessment.AgentResult(None, "groq", "bad"))
    assert assessment.warm_pool(db, "learned:data_scientist", {**node, "key": "sql"}, "beginner") == "failed"
    assert "sql" not in role_packs.bank("data_scientist")


def test_learned_roadmaps_share_question_pools_per_role():
    assert assessment.scope_for(None, SimpleNamespace(source="learned:data_scientist", id=3)) == "learned:data_scientist"
    assert assessment.scope_for(None, SimpleNamespace(source="gemini", id=3)) == "cur:3"


def test_api_second_goal_in_mock_uses_the_pack(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    fake_llm(monkeypatch, parse={"role": "Data Scientist", "horizon_weeks": None})
    h = login(client)
    roadmap(client, h, text="data scientist in 3 months")
    monkeypatch.setattr(config, "LLM_MODE", "mock")
    body = roadmap(client, h, text="I want to learn data science in 4 months").json()
    cur = client.get(f"/goals/{body['goal']['id']}/curriculum", headers=h).json()
    assert cur["source"] == "learned:data_scientist" and cur["nodes"]
    with make() as s:
        assert [c.source for c in s.scalars(select(Curriculum).order_by(Curriculum.id))] == ["gemini",
                                                                                            "learned:data_scientist"]
        assert {g.cluster_id for g in s.scalars(select(Goal))} == {"learned:data_scientist"}
