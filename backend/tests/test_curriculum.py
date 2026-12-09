"""M3: validate_curriculum (FULL_SPEC section 5), the heuristic goal parser and the role templates. Pure Python."""
import random
from datetime import date

import pytest

from app import role_templates
from app.engine.curriculum import (horizon_from_text, parse_goal_heuristic, slugify, validate_curriculum)
from app.engine.graph_store import check_plan

TODAY = date(2026, 12, 9)


def node(key, hours=5, prio="must_have", prereqs=(), kind="topic", mentioned=0, **kw):
    return {"key": key, "title": key.replace("_", " ").title(), "summary": "", "prereqs": list(prereqs),
            "est_hours": hours, "priority": prio, "kind": kind, "subtopics": ["a", "b"],
            "evidence": {"mentioned_in": mentioned}, **kw}


def chain(n=6, hours=5, **kw):
    """n topics in a chain plus a capstone at the end."""
    nodes = [node(f"t{i}", hours, prereqs=[f"t{i - 1}"] if i else [], **kw) for i in range(n)]
    return {"role": "Tester", "rationale": "r", "nodes": nodes + [node("cap", 6, prereqs=[f"t{n - 1}"], kind="project")]}


# --- goal parsing ---

@pytest.mark.parametrize("text,weeks", [("AI Engineer in 3 months", 13), ("in 12 weeks", 12), ("within six weeks", 6),
                                        ("in 1 year", 52), ("in 2 yrs", 104), ("in 10 days", 1), ("ASAP", None),
                                        ("a 6-month plan", 26), ("more than ever", None)])
def test_horizon_from_text(text, weeks):
    assert horizon_from_text(text) == weeks


def test_parse_goal_deadline_wins_and_role_matches_aliases():
    p = parse_goal_heuristic("I want to be an AI Engineer in 3 months", None, TODAY)
    assert (p["role"], p["template"], p["horizon_weeks"], p["horizon_from"]) == ("AI Engineer", "ai_engineer", 13, "text")
    assert p["deadline"] == "2027-03-10"
    p = parse_goal_heuristic("machine learning engineer in 3 months", date(2027, 1, 6), TODAY)
    assert (p["template"], p["horizon_weeks"], p["horizon_from"]) == ("ai_engineer", 4, "deadline")
    p = parse_goal_heuristic("Become a data analyst", None, TODAY)
    assert (p["template"], p["horizon_weeks"], p["horizon_from"]) == ("data_analyst", 12, "default")
    p = parse_goal_heuristic("I want to become a pastry chef within six weeks", None, TODAY)
    assert (p["template"], p["role"]) == (None, "Pastry chef")
    with pytest.raises(ValueError):
        parse_goal_heuristic("data analyst", TODAY, TODAY)


def test_match_role_prefers_the_longest_alias():
    assert role_templates.match_role("machine learning engineer") == "ai_engineer"
    assert role_templates.match_role("a backend developer") == "backend_developer"
    assert role_templates.match_role("full-stack web developer") == "fullstack_mern"
    assert role_templates.match_role("chef") is None


# --- validation rules ---

def test_keys_slugified_titles_and_summaries_cleaned():
    plan = chain()
    plan["nodes"][0] |= {"key": "Python Core!", "title": "Python https://x.io/p basics " + "x" * 100, "summary": "s" * 500}
    plan["nodes"][1]["prereqs"] = ["Python Core!"]
    out, _ = validate_curriculum(plan, 12, 10)
    first = out["nodes"][0]
    assert first["key"] == "python_core" and "http" not in first["title"] and len(first["title"]) <= 80
    assert len(first["summary"]) == 300 and out["nodes"][1]["prereqs"] == ["python_core"]


@pytest.mark.parametrize("change,msg", [
    (lambda p: p["nodes"].__setitem__(1, {**p["nodes"][1], "key": "t0"}), "duplicate"),
    (lambda p: p["nodes"][2]["prereqs"].append("ghost"), "unknown prerequisite"),
    (lambda p: p.__setitem__("nodes", p["nodes"][:5]), "at least 6"),
    (lambda p: p["nodes"][0].__setitem__("priority", "critical"), "priority"),
    (lambda p: p["nodes"][0].__setitem__("est_hours", 0), "est_hours"),
    (lambda p: p["nodes"][0].__setitem__("est_hours", "lots"), "number"),
    (lambda p: [n.__setitem__("priority", "nice_to_have") for n in p["nodes"]], "must_have"),
], ids=["duplicate-key", "hallucinated-prereq", "too-few", "bad-priority", "zero-hours", "text-hours", "no-must"])
def test_invalid_plans_are_rejected(change, msg):
    plan = chain()
    change(plan)
    with pytest.raises(ValueError, match=msg):
        validate_curriculum(plan, 12, 10)


def test_cycle_is_broken_at_the_weakest_edge():
    plan = chain()
    plan["nodes"][0]["prereqs"] = ["t3"]  # t0 -> t3 -> t2 -> t1 -> t0
    for i, seen in enumerate([5, 1, 5, 9]):
        plan["nodes"][i]["evidence"] = {"mentioned_in": seen}
    out, report = validate_curriculum(plan, 12, 10)
    assert report["dropped_edges"] == ["t2 -> t1"]  # t1 has the least evidence of the prerequisites in the cycle
    plan = chain()
    plan["nodes"][0]["prereqs"] = ["t3"]  # all evidence equal -> the last declared edge goes
    assert validate_curriculum(plan, 12, 10)[1]["dropped_edges"] == ["t3 -> t2"]
    assert "circular" in out["rationale"]
    check_plan(out)


def test_capstone_added_when_missing_and_scheduled_last():
    plan = chain()
    plan["nodes"] = plan["nodes"][:-1]
    out, report = validate_curriculum(plan, 12, 10)
    assert out["nodes"][-1]["kind"] == "project" and out["nodes"][-1]["prereqs"] == ["t5"]
    assert "capstone" in " ".join(report["notes"]).lower()
    ends = report["ends_week"]
    assert out["nodes"][-1]["week_end"] >= 0.75 * ends
    assert validate_curriculum(plan, 12, 10, job_ready=False)[0]["nodes"][-1]["kind"] == "topic"


def test_weeks_are_filled_greedily_and_projects_start_a_week():
    out, report = validate_curriculum(chain(6, 3), 12, 5)  # 3h topics in 5h weeks
    spans = [(n["key"], n["week_start"], n["week_end"]) for n in out["nodes"]]
    assert spans == [("t0", 1, 1), ("t1", 1, 2), ("t2", 2, 2), ("t3", 2, 3), ("t4", 3, 3), ("t5", 4, 4),
                     ("cap", 5, 6)]  # week 3 is full after t4; the project starts a fresh week
    assert report["fits"] and report["warnings"] == [] and report["ends_week"] == 6


def test_budget_scales_then_demotes_then_drops_and_says_so():
    plan = chain(6, 10)  # 66 h of must_have
    plan["nodes"].insert(0, node("extra", 8, "nice_to_have"))
    out, r = validate_curriculum(plan, 6, 10)  # budget 51 h, capacity 60 h
    assert r["scale"] == pytest.approx(51 / 66, abs=0.01) and not r["fits"]
    assert sum(n["est_hours"] for n in out["nodes"] if n["priority"] == "must_have") <= 51
    assert r["warnings"][0].startswith("Tester in 6 weeks at 10 h/week isn't realistic")
    assert "Here's the part that fits, ending in week" in r["warnings"][0]
    tight, r = validate_curriculum(chain(6, 10), 3, 5)  # a pure chain: nothing can be demoted
    assert r["scale"] == 0.6 and r.get("core_too_big")
    assert "Even the core topics don't fit" in r["warnings"][0] and any("cut to 60%" in w for w in r["warnings"])
    assert any("past your 3-week deadline" in w for w in r["warnings"])
    assert any(n["kind"] == "project" for n in tight["nodes"])  # the capstone is never dropped


def test_lowest_evidence_must_have_leaf_is_demoted_first():
    plan = chain(4, 10)
    plan["nodes"][:0] = [node("a", 10, mentioned=9), node("b", 10, mentioned=1)]  # two must_have leaves
    out, r = validate_curriculum(plan, 4, 10)  # budget 34 h < 66 h x 60% -> scale 0.6, then demote
    assert r["scale"] == 0.6
    touched = r["demoted"] + r["dropped"]
    assert touched[0] == "B" and "A" not in touched
    assert next(n for n in out["nodes"] if n["key"] == "a")["priority"] == "must_have"


def test_node_count_scales_with_the_horizon():
    plan = {"role": "Wide", "rationale": "r", "nodes": [node(f"n{i}", 1, "nice_to_have" if i % 2 else "must_have")
                                                        for i in range(20)] + [node("cap", 2, kind="project")]}
    out, r = validate_curriculum(plan, 4, 40)  # at most 8 nodes for a 4-week goal
    assert len(out["nodes"]) == 8 and len(r["dropped"]) == 13


def test_bad_horizon_or_hours_rejected():
    for weeks, hours in ((0, 5), (200, 5), (12, 0), (12, 100)):
        with pytest.raises(ValueError):
            validate_curriculum(chain(), weeks, hours)


def test_slugify():
    assert slugify("  React: Hooks & State ") == "react_hooks_state" and slugify("!!!") == ""


# --- role templates ---

@pytest.mark.parametrize("name", sorted(role_templates.role_templates()))
def test_every_role_template_fits_its_default_horizon_at_10_hours(name):
    t = role_templates.role_templates()[name]
    out, r = validate_curriculum(role_templates.role_plan(name), t["default_weeks"], 10, t["job_ready"])
    assert r["fits"] and r["ends_week"] <= t["default_weeks"] and not r["dropped_edges"]
    assert 10 <= len(t["nodes"]) <= 24 and any(n["kind"] == "project" for n in out["nodes"])


def test_acceptance_ai_engineer_in_3_months():
    p = parse_goal_heuristic("I want to be an AI Engineer in 3 months", None, TODAY)
    plan, r = validate_curriculum(role_templates.role_plan(p["template"]), p["horizon_weeks"], 12)
    assert r["fits"] and r["warnings"] == [] and r["ends_week"] <= 13
    assert all(n["week_start"] and n["week_end"] for n in plan["nodes"])
    plan, r = validate_curriculum(role_templates.role_plan(p["template"]), p["horizon_weeks"], 5)
    assert not r["fits"] and r["warnings"][0].startswith("AI Engineer in 13 weeks at 5 h/week isn't realistic")


# --- property test: random DAGs (seeded, no extra dependency) ---

@pytest.mark.parametrize("seed", range(40))
def test_random_plans_always_validate_to_a_schedulable_dag(seed):
    rng = random.Random(seed)
    n = rng.randint(6, 22)
    nodes = []
    for i in range(n):
        prereqs = rng.sample([f"k{j}" for j in range(i)], k=min(i, rng.randint(0, 3)))
        nodes.append(node(f"k{i}", rng.choice([1, 2, 4, 8, 15]), rng.choice(["must_have", "must_have", "nice_to_have"]),
                          prereqs, mentioned=rng.randint(0, 10)))
    if rng.random() < 0.4 and n > 3:  # inject a back edge -> cycle
        nodes[0]["prereqs"].append(f"k{n - 1}")
    nodes[0]["priority"] = "must_have"
    weeks, hours = rng.randint(1, 30), rng.choice([2, 5, 10, 20])
    plan = {"role": "R", "rationale": "r", "nodes": nodes}
    out, r = validate_curriculum(plan, weeks, hours)
    check_plan(out)  # acyclic, known prereqs, unique keys, a must_have node
    keys = [n["key"] for n in out["nodes"]]
    assert len(keys) <= min(24, max(6, 2 * weeks)) or len(keys) == len({k for k in keys})
    must = sum(n["est_hours"] for n in out["nodes"] if n["priority"] == "must_have")
    assert must <= 0.85 * weeks * hours + 1e-6 or r.get("core_too_big")
    assert r["fits"] or r["warnings"]  # never silently cut
    pos = {k: i for i, k in enumerate(keys)}
    for n in out["nodes"]:
        assert all(pos[p] < pos[n["key"]] for p in n["prereqs"])  # prerequisites come first
        assert 1 <= n["week_start"] <= n["week_end"]
    if r["fits"] and not r["dropped_edges"]:  # nothing changed -> every original must_have is still must_have
        original = {n["key"] for n in nodes if n["priority"] == "must_have"}
        assert original <= {n["key"] for n in out["nodes"] if n["priority"] == "must_have"}
