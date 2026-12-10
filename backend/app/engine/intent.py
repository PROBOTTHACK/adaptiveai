"""Intent router rules (FULL_SPEC 2.1 "intent router", M9b). Pure Python, no LLM.

A learner's free-text request ("skip SQL, I know it", "I only have 5 hours a week now") becomes ONE action from a
fixed list. `heuristic` is the mock path and the live fallback; `validate` checks any proposal (the LLM's or the
heuristic's) against the roadmap and writes the sentence the learner confirms. Nothing here changes state.
"""
import re

ACTIONS = ("open", "test_out", "explain", "set_weekly_hours", "replan", "unknown")
MIN_HOURS, MAX_HOURS = 1, 80  # same bound as engine/curriculum.validate_curriculum
MAX_TEXT = 300
_WORD = re.compile(r"[a-z0-9+#.]+")
_HOURS = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:h|hrs?|hours?)\b")
_STOP = {"a", "an", "and", "the", "i", "im", "i'm", "me", "my", "to", "it", "is", "am", "on", "of", "in", "for", "this",
         "that", "with", "now", "please", "can", "you", "do", "want", "let", "lets", "just", "already", "know", "skip",
         "open", "start", "learn", "study", "why", "what", "test", "out", "go", "basics", "intro", "introduction"}
_EXPLAIN = re.compile(r"\b(why|detour|explain|reason|how come)\b")
_TEST_OUT = re.compile(r"\b(skip|test[ -]?out|already know|i know|know it|know this|know that|familiar with)\b")
_REPLAN = re.compile(r"\b(re-?plan|redo (my|the) plan|new plan|behind|catch up|too much|reorgani[sz]e|less time)\b")
_OPEN = re.compile(r"\b(open|start|learn|study|go to|teach me|continue)\b")


def _words(text: str) -> set[str]:
    return {w.strip(".") for w in _WORD.findall(text.lower())} - _STOP - {""}


def match_topic(text: str, topics: list[dict]) -> dict | None:
    """The topic the text names: its title or key verbatim (longest wins), else the best word overlap covering at
    least half the title's words. None when nothing is close enough: a wrong topic is never guessed."""
    low = f" {text.lower()} "
    verbatim = [t for t in topics if f" {t['title'].lower()} " in low or f" {t['key'].replace('_', ' ')} " in low
                or f" {t['key']} " in low]
    if verbatim:
        return max(verbatim, key=lambda t: len(t["title"]))
    said, best, score = _words(text), None, 0.0
    for t in topics:
        title = _words(t["title"]) or _words(t["key"].replace("_", " "))
        common = len(said & title)
        s = common / len(title) if title else 0
        if common and s >= 0.5 and s > score:
            best, score = t, s
    return best


def heuristic(text: str, topics: list[dict]) -> dict:
    """{action, topic (key) | None, hours | None} by keywords."""
    low = text.lower()
    m = _HOURS.search(low)
    if m:
        return {"action": "set_weekly_hours", "topic": None, "hours": float(m.group(1).replace(",", "."))}
    topic = match_topic(text, topics)
    key = topic["key"] if topic else None
    if _EXPLAIN.search(low):
        return {"action": "explain", "topic": key, "hours": None}
    if _TEST_OUT.search(low) and key:
        return {"action": "test_out", "topic": key, "hours": None}
    if _REPLAN.search(low):
        return {"action": "replan", "topic": None, "hours": None}
    if key and (_OPEN.search(low) or len(_words(text)) <= 4):
        return {"action": "open", "topic": key, "hours": None}
    return {"action": "unknown", "topic": None, "hours": None}


def examples(topics: list[dict], statuses: dict[str, str]) -> list[str]:
    """Example requests built from this roadmap (shown under the box and after an unknown request)."""
    ready = [t["title"] for t in topics if statuses.get(t["key"]) == "pending_diagnostic" and t["kind"] != "project"]
    first = ready[0] if ready else (topics[0]["title"] if topics else "the next topic")
    return [f"I already know {first}", "I only have 5 hours a week now", "Why am I on this detour?", "Redo my plan"]


def _unknown(note: str, topics, statuses) -> dict:
    return {"action": "unknown", "topic": None, "hours": None, "ok": False, "note": note,
            "confirm_text": "I couldn't match that to something I can do. Try one of these:",
            "examples": examples(topics, statuses)}


def validate(proposal: dict, topics: list[dict], statuses: dict[str, str], weekly_hours: float) -> dict:
    """Check a proposal against the roadmap. Returns {action, topic {key,title,node_id} | None, hours, ok, note,
    confirm_text, examples}. A test-out that is no longer allowed becomes "open" (the reason is in `note`)."""
    action = proposal.get("action")
    if action not in ACTIONS or action == "unknown":
        return _unknown("", topics, statuses)
    by_key = {t["key"]: t for t in topics}
    t = by_key.get(proposal.get("topic") or "")
    topic = {"key": t["key"], "title": t["title"], "node_id": t["id"]} if t else None
    out = {"action": action, "topic": topic, "hours": None, "ok": True, "note": "", "examples": []}
    if action in ("open", "test_out") and t is None:
        return _unknown("I couldn't tell which topic you mean.", topics, statuses)
    if action == "test_out" and (t["kind"] == "project" or statuses.get(t["key"]) != "pending_diagnostic"):
        why = ("Projects have no test-out." if t["kind"] == "project" else
               "Its test-out is only open before you start a topic." if statuses.get(t["key"]) != "locked" else
               "It unlocks once its prerequisites are done.")
        out.update(action="open", note=f"{t['title']} can't be tested out now. {why}")
    if action == "set_weekly_hours":
        try:
            hours = round(float(proposal.get("hours")), 1)
        except (TypeError, ValueError):
            return _unknown("How many hours a week? For example: 6 hours a week.", topics, statuses)
        if not MIN_HOURS <= hours <= MAX_HOURS:
            return _unknown(f"Weekly time must be between {MIN_HOURS} and {MAX_HOURS} hours.", topics, statuses)
        if hours == round(float(weekly_hours), 1):
            return {**_unknown(f"Your plan already uses {hours:g} hours a week.", topics, statuses), "examples": []}
        out["hours"] = hours
    out["confirm_text"] = confirm_text(out, weekly_hours)
    return out


def confirm_text(v: dict, weekly_hours: float) -> str:
    title = v["topic"]["title"] if v.get("topic") else None
    return {
        "open": f"Open {title}?",
        "test_out": f"Take the test-out for {title}? Pass it and the topic counts as known.",
        "explain": f"Show why {title} is where it is?" if title else "Show the latest decisions on your roadmap?",
        "set_weekly_hours": (f"Change your study time from {float(weekly_hours):g} to {v.get('hours') or 0:g} hours a "
                             "week? New lessons are sized to it."),
        "replan": "Ask for a re-plan of your remaining topics now?",
    }[v["action"]]
