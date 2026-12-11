"""M10b: role-pack quality: ready topics only, versions + refresh, pre-warm, promote, backfill."""
import json

import pytest
from sqlalchemy import select

from app import config, role_packs
from app.agents import assessment, orchestrator
from app.engine.graph_store import active_curriculum
from app.models import AgentRun, Goal, Job, NodeQuestionPool
from test_role_packs import live_build
from test_roadmap import fake_llm, login, roadmap

PACK = "data_scientist"


def qs(key, n=6, subs=("s0", "s1", "s2"), start=0):
    return [{"id": f"{key}_g{i}", "subtopic": subs[i % len(subs)], "question": f"{key} question number {i}?",
             "options": [f"a{i}", f"b{i}", f"c{i}", f"d{i}"], "correct_index": 0, "explanation": "e",
             "difficulty": "hard" if i % 3 == 0 else "medium"} for i in range(start, start + n)]


def fake_pools(monkeypatch, calls=None):
    def gen(node, level):
        if calls is not None:
            calls.append(node["key"])
        return assessment.AgentResult(qs(node["key"]), "groq", "6 of 6 verified by gemini")
    monkeypatch.setattr(assessment, "generate_pool", gen)


def fill(name=PACK, skip=()):
    for n in role_packs.template_of(name)["nodes"]:
        if n.get("kind") != "project" and n["key"] not in skip:
            role_packs.add_questions(name, n["key"], qs(n["key"]))


# --- ready topics ---

def test_a_pack_topic_is_served_only_with_a_full_covering_set(monkeypatch):
    live_build(monkeypatch, "data scientist in 3 months")
    role_packs.add_questions(PACK, "statistics", qs("statistics", n=5))
    assert assessment.bank_for(role_packs.cluster_id(PACK), "statistics") == []  # 5 < 6
    role_packs.add_questions(PACK, "sql_basics", qs("sql_basics", n=6, subs=("s0", "s1")))
    assert assessment.bank_for(role_packs.cluster_id(PACK), "sql_basics") == []  # s2 never asked
    role_packs.add_questions(PACK, "statistics", qs("statistics", n=1, start=5))
    assert len(assessment.bank_for(role_packs.cluster_id(PACK), "statistics")) == 6
    st = role_packs.status(PACK)
    assert (st["version"], st["topics"], st["ready"], st["questions"]) == (1, 10, 1, 12)
    assert "sql_basics" in st["missing"] and "capstone_analysis" not in st["missing"]


# --- versions + refresh ---

def test_refresh_archives_and_the_next_live_build_designs_version_2(monkeypatch):
    live_build(monkeypatch, "data scientist in 3 months")
    fill(PACK)
    assert role_packs.template_of(PACK)["version"] == 1
    assert role_packs.refresh(PACK) == 1 and role_packs.refresh(PACK) is None
    assert (role_packs.folder() / PACK / "history" / "template.v1.json").exists()
    assert role_packs.find("data scientist") is None and PACK not in role_packs.load_all()
    sent = []
    again = live_build(monkeypatch, "data scientist in 6 months", calls=sent)
    assert again.data["parsed"]["learned"] == PACK and again.data["parsed"]["learned_new"]
    assert role_packs.template_of(PACK)["version"] == 2
    assert role_packs.status(PACK)["ready"] == 10  # the bank survived the refresh


# --- pre-warm ---

def live_api(api, monkeypatch, calls=None):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    fake_llm(monkeypatch, parse={"role": "Data Scientist", "horizon_weeks": None})
    fake_pools(monkeypatch, calls)
    h = login(client)
    body = roadmap(client, h, text="data scientist in 3 months").json()
    return client, make, h, body


def test_a_new_pack_is_prewarmed_without_using_the_learners_budget(api, monkeypatch):
    calls = []
    client, make, h, body = live_api(api, monkeypatch, calls)
    with make() as s:
        [job] = s.scalars(select(Job).where(Job.type == "prewarm_pack")).all()
        assert job.goal_id is None and job.status == "done" and job.key.startswith(f"prewarm_pack:{PACK}:v1:")
        assert s.scalar(select(NodeQuestionPool).where(NodeQuestionPool.node_key == "statistics")).scope == \
            role_packs.cluster_id(PACK)
        goal = s.get(Goal, body["goal"]["id"])
        assert goal.parsed.get("learned") == PACK and "learned_new" not in goal.parsed
    st = role_packs.status(PACK)
    assert st["ready"] == st["topics"] == 10
    assert len(calls) == len(set(calls)) == 10  # the first topic's own job + 9 pre-warmed, never twice

    # a second learner reuses the pack: nothing to pre-warm again
    monkeypatch.setattr(config, "LLM_MODE", "live")
    roadmap(client, h, text="I want to learn data science in 4 months")
    with make() as s:
        assert len(s.scalars(select(Job).where(Job.type == "prewarm_pack")).all()) == 1


def test_prewarm_stops_at_its_daily_limit(api, monkeypatch):
    monkeypatch.setattr(config, "PACK_PREWARM_DAILY", 0)
    calls = []
    _, make, _, _ = live_api(api, monkeypatch, calls)
    with make() as s:
        job = s.scalar(select(Job).where(Job.type == "prewarm_pack"))
        assert job.status == "done" and job.progress["stage"] == "paused"
        assert orchestrator.prewarm_used_today(s) == 0
        s.add(AgentRun(goal_id=None, agent="assessment", task="node_questions", provider="groq", ok=True))
        s.commit()
        assert orchestrator.prewarm_used_today(s) == 1
    assert sorted(calls) == ["spreadsheets", "sql_basics"]  # only the learner's first unlocked topics


def test_mock_builds_never_prewarm(api, monkeypatch):
    client, make = api
    live_build(monkeypatch, "data scientist in 3 months")  # a pack exists; mock reuses it
    roadmap(client, login(client), text="data scientist in 3 months")
    with make() as s:
        assert s.scalars(select(Job).where(Job.type == "prewarm_pack")).all() == []


# --- promote ---

def test_promote_needs_a_complete_pack_and_writes_app_data_formats(monkeypatch, tmp_path):
    live_build(monkeypatch, "data scientist in 3 months")
    with pytest.raises(ValueError, match="no role pack"):
        role_packs.promote("nope", tmp_path)
    fill(PACK, skip=("statistics",))
    with pytest.raises(ValueError, match="statistics"):
        role_packs.promote(PACK, tmp_path)
    fill(PACK)
    paths = role_packs.promote(PACK, tmp_path)
    t, b, w = (json.loads(p.read_text(encoding="utf-8")) for p in paths)
    assert t["name"] == PACK and "data scientist" in t["aliases"] and 4 <= t["default_weeks"] <= 52
    assert {"name", "role", "aliases", "default_weeks", "job_ready", "nodes"} <= set(t)
    assert "provider" not in t and "uses" not in t
    keys = [n["key"] for n in t["nodes"] if n.get("kind") != "project"]
    assert list(b["nodes"]) == keys and b["nodes"]["statistics"][0]["id"] == "statistics_1"
    for k in keys:
        subs = [f"s{i}" for i, _ in enumerate(next(n for n in t["nodes"] if n["key"] == k)["subtopics"])]
        assert all(assessment.lint_question(q, subs) is None for q in b["nodes"][k])
        assert any(q.get("difficulty") == "hard" for q in b["nodes"][k])
    assert all(s["url"].startswith("https://") and len(s["content"]) <= role_packs.EXCERPT_CHARS for s in w["sources"])
    with pytest.raises(ValueError, match="--force"):
        role_packs.promote(PACK, tmp_path)
    assert role_packs.promote(PACK, tmp_path, force=True) == paths


# --- backfill ---

def test_backfill_links_or_creates_packs_for_old_custom_roadmaps(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "LLM_MODE", "live")
    fake_llm(monkeypatch, parse={"role": "Data Scientist", "horizon_weeks": None})
    fake_pools(monkeypatch)
    real_create = role_packs.create
    monkeypatch.setattr(role_packs, "create", lambda *a, **k: None)  # as before packs existed
    h = login(client)
    gid = roadmap(client, h, text="data scientist in 3 months").json()["goal"]["id"]
    monkeypatch.setattr(role_packs, "create", real_create)
    with make() as s:
        goal = s.get(Goal, gid)
        assert goal.cluster_id == "custom"
        cur = active_curriculum(s, gid)
        s.add(NodeQuestionPool(scope=f"cur:{cur.id}", node_key="statistics", level="beginner",
                               questions=qs("statistics"), served_by="groq", verified_by="gemini"))
        s.commit()
        assert role_packs.backfill(s, dry_run=True) == [f"goal {gid}: would create a pack for 'Data Scientist'"]
        assert s.get(Goal, gid).cluster_id == "custom" and role_packs.load_all() == {}
        [line] = role_packs.backfill(s)
        s.commit()
        assert line == f"goal {gid}: created pack {PACK} with 18 questions"  # + the 2 first topics' pools
        assert s.get(Goal, gid).cluster_id == role_packs.cluster_id(PACK)
        assert role_packs.status(PACK)["ready"] == 3 and role_packs.backfill(s) == []
