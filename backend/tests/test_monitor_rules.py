"""M8b: Learner Monitor formulas (engine/monitor.py) and re-plan rules (engine/replan.py), fixed numbers."""
from datetime import date, timedelta

import pytest

from app.engine import monitor as m
from app.engine import replan as r

D = date(2026, 12, 9)


def topic(key, hours, ws, we, priority="must_have", prereqs=(), kind="topic", mentions=0):
    return {"id": hash(key) % 1000, "key": key, "title": key.title(), "summary": "", "est_hours": hours,
            "priority": priority, "kind": kind, "prereqs": list(prereqs), "week_start": ws, "week_end": we,
            "subtopics": [{"key": "s0", "title": "Basics"}], "evidence": {"mentioned_in": mentions}}


TOPS = [topic("a", 10, 1, 1), topic("b", 20, 2, 3, prereqs=["a"]), topic("c", 6, 4, 4, "nice_to_have", ["a"]),
        topic("d", 8, 4, 5, prereqs=["b"]), topic("cap", 10, 6, 6, kind="project", prereqs=["d"])]


def test_planned_hours_spread_evenly_over_weeks():
    assert m.planned_hours(TOPS, 0) == 0
    assert m.planned_hours(TOPS, 1) == 10
    assert m.planned_hours(TOPS, 2) == 20  # a + half of b
    assert m.planned_hours(TOPS, 3.5) == 10 + 20 + 3 + 2  # c half done, d a quarter
    assert m.planned_hours(TOPS, 99) == 54


def test_done_hours_count_finished_topics_and_lesson_share():
    statuses = {"a": "skipped", "b": "open", "c": "locked", "d": "paused"}
    assert m.done_hours(TOPS, statuses, {"b": 0.5, "d": 2.0}) == 10 + 10 + 8


@pytest.mark.parametrize("done,planned,status,ratio", [
    (0, 0.5, "on_track", 1.0), (12, 10, "ahead", 1.2), (11.5, 10, "ahead", 1.15), (8.5, 10, "on_track", 0.85),
    (8, 10, "behind", 0.8), (0, 30, "behind", 0.0),
])
def test_pace_thresholds(done, planned, status, ratio):
    assert m.pace(done, planned) == {"ratio": ratio, "status": status}


def test_struggle_terms_and_clamps():
    assert m.struggle(None, 0, 0, 2, 0) == 0  # nothing yet
    assert m.struggle(0.5, 2, 180, 2, 1) == pytest.approx(0.2 + 0.25 / 3 + 0.1 + 0.075, abs=1e-3)
    assert m.struggle(0.0, 9, 10_000, 1, 9) == pytest.approx(1.0)  # every term clamps at its weight
    assert m.struggle(1.0, 1, 30, 0, 0) == 0  # no estimate: no time term


def test_engagement_and_idle():
    active = {D, D - timedelta(days=1), D - timedelta(days=6), D - timedelta(days=7)}
    assert m.engagement(active, D) == round(3 / 7, 2)
    assert m.idle_days(active, D + timedelta(days=4), D - timedelta(days=30)) == 4
    assert m.idle_days(set(), D, D - timedelta(days=2)) == 2


@pytest.mark.parametrize("days,skipped,review,risk", [
    (0, False, None, 0.0), (15, False, None, 0.5), (15, True, None, 0.75), (60, True, None, 1.0),
    (15, False, True, 0.25), (1, False, False, 1.0),
])
def test_retention_risk(days, skipped, review, risk):
    assert m.retention_risk(days, skipped, review) == risk


def test_behind_days_counts_the_current_run_including_gaps():
    snaps = {D - timedelta(days=i): "behind" for i in range(0, 7)}
    assert m.behind_days(snaps, D) == 7
    snaps[D - timedelta(days=3)] = "on_track"
    assert m.behind_days(snaps, D) == 3
    gaps = {D - timedelta(days=9): "on_track", D - timedelta(days=8): "behind", D - timedelta(days=1): "behind"}
    assert m.behind_days(gaps, D) == 9  # idle days inside the run count
    assert m.behind_days({D: "on_track"}, D) == 0 and m.behind_days({}, D) == 0


# --- re-plan rules ---

def test_heuristic_drops_optional_leaves_and_keeps_must_haves():
    statuses = {"a": "passed", "b": "open"}
    plan, summary = r.heuristic(TOPS, statuses, week=3, weeks=4, hours=10, role="Dev")
    keys = [n["key"] for n in plan["nodes"]]
    assert "c" not in keys and summary["dropped"] == ["C"]
    assert {"a", "b", "d", "cap"} <= set(keys)
    done = next(n for n in plan["nodes"] if n["key"] == "a")
    assert (done["week_start"], done["week_end"]) == (1, 1)  # finished topics keep their weeks
    assert min(n["week_start"] for n in plan["nodes"] if n["key"] != "a") == 3  # the rest restarts this week
    assert all(n["priority"] == "must_have" for n in plan["nodes"] if n["key"] in "abd")


def test_no_offer_when_it_fits_or_nothing_optional_can_go():
    assert r.heuristic(TOPS, {}, week=1, weeks=20, hours=10, role="Dev") is None
    assert r.heuristic(TOPS, {"c": "skipped"}, week=3, weeks=1, hours=5, role="Dev") is None


def test_optional_topics_others_depend_on_are_kept():
    tops = TOPS + [topic("e", 4, 5, 5, prereqs=["c"])]
    assert r.heuristic(tops, {}, week=1, weeks=3, hours=10, role="Dev") is None  # c is needed by e: no offer


def test_ai_proposal_is_checked():
    statuses = {"a": "passed"}
    plan, summary = r.check_proposal({"order": ["b", "d", "cap"], "drop": ["c"]}, TOPS, statuses, 2, 4, 10, "Dev")
    assert summary["dropped"] == ["C"] and [n["key"] for n in plan["nodes"]] == ["a", "b", "d", "cap"]
    for bad, why in [({"order": ["b", "d", "cap", "c"], "drop": ["d"]}, "optional"),
                     ({"order": ["d", "b", "cap"], "drop": ["c"]}, "before"),
                     ({"order": ["b", "cap"], "drop": ["c"]}, "every kept"),
                     ({"order": ["b", "c", "d", "cap"], "drop": []}, "nothing dropped"),
                     ({"order": ["b", "d", "cap"], "drop": ["a"]}, "optional")]:
        with pytest.raises(ValueError, match=why):
            r.check_proposal(bad, TOPS, statuses, 2, 4, 10, "Dev")


def test_weeks_left():
    assert r.weeks_left(D, D + timedelta(days=15)) == 3 and r.weeks_left(D, D - timedelta(days=5)) == 1
