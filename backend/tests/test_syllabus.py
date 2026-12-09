"""M7: pure syllabus rules (engine/syllabus.py)."""
import pytest

from app.engine import syllabus as rules
from app.llm import router

TOPIC = {"key": "js_async", "title": "Promises & async/await",
         "subtopics": [{"key": "s0", "title": "The event loop"}, {"key": "s1", "title": "Promises"},
                       {"key": "s2", "title": "async/await"}]}
PROPOSAL = router.load_fixture("node_syllabus")["lessons"]


def lesson(**kw):
    return {**PROPOSAL[0], **kw}


@pytest.mark.parametrize("hours,weekly", [(2, 10), (10, 10), (10, 3), (40, 20), (1, 1)])
def test_heuristic_covers_every_subtopic_within_daily_time_and_cap(hours, weekly):
    daily = rules.daily_minutes(weekly)
    out = rules.heuristic_syllabus(TOPIC, hours, daily)
    assert 2 <= len(out) <= rules.MAX_LESSONS
    assert {x["subtopic"] for x in out if x["kind"] == "lesson"} == {"s0", "s1", "s2"}
    assert all(rules.MIN_MINUTES <= x["est_minutes"] <= daily for x in out)
    assert [x["day_index"] for x in out] == list(range(1, len(out) + 1))
    assert len({x["key"] for x in out}) == len(out) and out[-1]["kind"] == "practice"
    assert all(len(x["objectives"]) == 3 and len(x["search_queries"]) == 2 for x in out)


def test_heuristic_splits_long_subtopics_and_adds_mini_projects():
    topic = {**TOPIC, "subtopics": [{"key": f"s{i}", "title": f"Part {i}"} for i in range(6)]}
    out = rules.heuristic_syllabus(topic, 30, 60)  # 6 x 240 minutes at 60 a day would need 24 parts: capped
    assert len(out) == rules.MAX_LESSONS and out[-1]["kind"] == "practice"
    assert {x["subtopic"] for x in out if x["kind"] == "lesson"} == {f"s{i}" for i in range(6)}
    assert any("(part 2)" in x["title"] for x in out) and [x["kind"] for x in out].count("project") >= 1


def test_daily_minutes():
    assert rules.daily_minutes(10) == 120 and rules.daily_minutes(0.5) == 20


def test_valid_proposal_is_normalized():
    out = rules.validate_syllabus(PROPOSAL, TOPIC, 3, 60)
    assert [x["subtopic"] for x in out] == ["s0", "s1", "s2", None]
    assert [x["key"] for x in out] == ["event_loop", "promises", "async_await", "async_practice"]
    assert all(x["est_minutes"] <= 60 for x in out)


def test_totals_are_scaled_to_the_topic_hours():
    out = rules.validate_syllabus([lesson(key=f"k{i}", subtopic=i % 3 + 1, est_minutes=10) for i in range(6)],
                                  TOPIC, 5, 120)
    assert abs(sum(x["est_minutes"] for x in out) - 300) <= 300 * rules.TOTAL_TOLERANCE


@pytest.mark.parametrize("bad,why", [
    ([lesson(subtopic=1), lesson(key="b", subtopic=2)], "subtopics without a lesson"),
    ([lesson(), lesson()], "unique"),
    ([lesson(kind="lecture")], "unknown kind"),
    ([lesson(subtopic=None), lesson(key="b", subtopic=2), lesson(key="c", subtopic=3)], "must teach"),
    ([lesson(objectives=["a", "b"])], "3 objectives"),
    ([lesson(search_queries=["q"])], "2 search queries"),
    ([lesson(est_minutes=0)], "positive"),
    ([lesson(key=f"k{i}") for i in range(13)], "1-12"),
    ([], "1-12"),
])
def test_bad_proposals_are_rejected(bad, why):
    with pytest.raises(ValueError, match=why):
        rules.validate_syllabus(bad, TOPIC, 3, 60)


def test_partial_topics_list_only_weak_and_topic_wide_lessons():
    out = rules.validate_syllabus(PROPOSAL, TOPIC, 3, 60)
    assert [x["key"] for x in rules.for_status(out, "partial", ["s1"])] == ["promises", "async_practice"]
    assert len(rules.for_status(out, "open", ["s1"])) == 4


@pytest.mark.parametrize("n,need", [(0, 0), (1, 1), (4, 4), (5, 4), (6, 5), (10, 8)])
def test_gate_opens_at_80_percent(n, need):
    assert rules.gate_at(n) == need
