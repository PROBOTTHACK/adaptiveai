"""M9b: intent rules (engine/intent.py): keyword heuristic, topic matching, validation. Pure, no DB."""
import pytest

from app.engine import intent

TOPICS = [
    {"id": 1, "key": "html_basics", "title": "HTML Basics", "kind": "topic"},
    {"id": 2, "key": "sql", "title": "SQL", "kind": "topic"},
    {"id": 3, "key": "react_hooks", "title": "React Hooks", "kind": "topic"},
    {"id": 4, "key": "node_rest_api", "title": "REST APIs with Node.js", "kind": "topic"},
    {"id": 5, "key": "capstone", "title": "Capstone Project", "kind": "project"},
]
STATUSES = {"html_basics": "pending_diagnostic", "sql": "pending_diagnostic", "react_hooks": "locked",
            "node_rest_api": "open", "capstone": "pending_diagnostic"}


@pytest.mark.parametrize("text, action, topic, hours", [
    ("I only have 5 hours a week now", "set_weekly_hours", None, 5.0),
    ("can I do 7.5h per week instead", "set_weekly_hours", None, 7.5),
    ("skip SQL, I know it", "test_out", "sql", None),
    ("I already know html basics", "test_out", "html_basics", None),
    ("test out of react hooks", "test_out", "react_hooks", None),
    ("why am I on this detour?", "explain", None, None),
    ("why is REST APIs with Node.js next", "explain", "node_rest_api", None),
    ("redo my plan", "replan", None, None),
    ("I'm behind, help me catch up", "replan", None, None),
    ("open react hooks", "open", "react_hooks", None),
    ("SQL", "open", "sql", None),
    ("tell me a joke about cats", "unknown", None, None),
    ("skip", "unknown", None, None),
])
def test_heuristic(text, action, topic, hours):
    assert intent.heuristic(text, TOPICS) == {"action": action, "topic": topic, "hours": hours}


def test_match_topic_never_guesses():
    assert intent.match_topic("rest apis", TOPICS)["key"] == "node_rest_api"  # 2 of 4 title words
    assert intent.match_topic("node", TOPICS) is None  # 1 of 4 title words: too far
    assert intent.match_topic("hooks", TOPICS)["key"] == "react_hooks"  # 1 of 2
    assert intent.match_topic("something else entirely", TOPICS) is None
    assert intent.match_topic("the react_hooks topic", TOPICS)["key"] == "react_hooks"  # key verbatim


def test_validate_test_out_open_and_topic_checks():
    ok = intent.validate({"action": "test_out", "topic": "sql"}, TOPICS, STATUSES, 10)
    assert ok["action"] == "test_out" and ok["topic"] == {"key": "sql", "title": "SQL", "node_id": 2}
    assert ok["confirm_text"].startswith("Take the test-out for SQL?") and ok["ok"]
    started = intent.validate({"action": "test_out", "topic": "node_rest_api"}, TOPICS, STATUSES, 10)
    assert started["action"] == "open" and "only open before you start" in started["note"]
    locked = intent.validate({"action": "test_out", "topic": "react_hooks"}, TOPICS, STATUSES, 10)
    assert locked["action"] == "open" and "prerequisites" in locked["note"]
    project = intent.validate({"action": "test_out", "topic": "capstone"}, TOPICS, STATUSES, 10)
    assert project["action"] == "open" and "Projects" in project["note"]
    made_up = intent.validate({"action": "open", "topic": "kubernetes"}, TOPICS, STATUSES, 10)
    assert made_up["action"] == "unknown" and made_up["examples"][0] == "I already know HTML Basics"
    assert intent.validate({"action": "explain", "topic": None}, TOPICS, STATUSES, 10)["confirm_text"] == \
        "Show the latest decisions on your roadmap?"
    assert intent.validate({"action": "delete_goal"}, TOPICS, STATUSES, 10)["action"] == "unknown"


def test_validate_weekly_hours_bounds():
    v = intent.validate({"action": "set_weekly_hours", "hours": 6}, TOPICS, STATUSES, 12)
    assert v["hours"] == 6 and v["confirm_text"].startswith("Change your study time from 12 to 6 hours a week?")
    for bad in (0, 0.5, 81, "lots", None):
        assert intent.validate({"action": "set_weekly_hours", "hours": bad}, TOPICS, STATUSES, 12)["action"] == "unknown"
    same = intent.validate({"action": "set_weekly_hours", "hours": 12}, TOPICS, STATUSES, 12)
    assert same["action"] == "unknown" and "already uses 12" in same["note"]
