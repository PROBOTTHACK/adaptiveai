"""M5: skill dictionary, mention counting and node evidence (engine/skills.py)."""
import pytest

from app import role_templates
from app.engine import skills


@pytest.mark.parametrize("text,skill", [("We use PyTorch daily", "deep_learning"), ("torch and friends", "deep_learning"),
                                        ("LLM applications", "llm_apis"), ("Node.js backends", "node"),
                                        ("A/B testing culture", "ab_testing"), ("Strong SQL", "sql"),
                                        ("REACT and Redux", "react")])
def test_aliases_normalize_to_one_skill(text, skill):
    assert skill in skills.skills_in(text)


@pytest.mark.parametrize("text,absent", [("Google Cloud", "sql"), ("express delivery", "react"),
                                         ("reactive programming", "react"), ("unsqlable", "sql"),
                                         ("a sequel", "sql"), ("frameworks", "rag")])
def test_matching_is_whole_word(text, absent):
    assert absent not in skills.skills_in(text)


def test_count_skills_counts_each_document_once():
    docs = [{"url": "u1", "title": "Python", "content": "python python pandas"},
            {"url": "u2", "title": "x", "content": "Python and SQL"},
            {"url": "u3", "title": "x", "content": "nothing relevant"}]
    assert skills.count_skills(docs) == {"python": 2, "pandas": 1, "sql": 1}


def test_attach_evidence_counts_sources_and_replaces_llm_claims():
    docs = [{"url": f"https://e.org/{i}", "title": "t", "content": c} for i, c in
            enumerate(["python and pytorch", "python", "pytorch", "excel", "python"])]
    plan = {"nodes": [{"key": "py", "title": "Python basics", "evidence": {"mentioned_in": 99, "of": 99}},
                      {"key": "dl", "title": "Deep learning with PyTorch"},
                      {"key": "weird", "title": "Underwater basket weaving"},
                      {"key": "cap", "title": "Capstone in Python", "kind": "project"}]}
    out = skills.attach_evidence(plan, docs)
    ev = {n["key"]: n["evidence"] for n in out["nodes"]}
    assert ev["py"] == {"mentioned_in": 3, "of": 5, "sources": ["https://e.org/0", "https://e.org/1", "https://e.org/4"]}
    assert (ev["dl"]["mentioned_in"], ev["dl"]["of"]) == (2, 5)
    assert ev["weird"] == {} and ev["cap"] == {}
    assert plan["nodes"][0]["evidence"]["mentioned_in"] == 99  # the input is not changed
    assert all(n["evidence"] == {} for n in skills.attach_evidence(plan, [])["nodes"])


def test_every_template_topic_maps_to_a_known_skill():
    known = set(skills._dictionary()["skills"])
    for name in role_templates.role_templates():
        for n in role_templates.role_plan(name)["nodes"]:
            if n.get("kind") != "project":
                assert skills.node_skills(n) and skills.node_skills(n) <= known, (name, n["key"])


def test_frequency_table_has_labels_and_counts_only():
    table = skills.frequency_table({"python": 9, "sql": 4}, 10)
    assert table == "- Python: 9 of 10\n- SQL: 4 of 10"
