"""Topic syllabus rules (FULL_SPEC 2.3 + section 3, M7): heuristic daily lessons, validation of a DeepDive proposal,
partial-topic filtering and the gate's 80% rule. Pure Python, no LLM.

A lesson is {key, title, subtopic (key or None), objectives[3], est_minutes, kind, search_queries[2], day_index}.
`kind`: lesson (teaches one subtopic) | practice | project | review (these may span the whole topic: subtopic None).
"""
import math
import re

KINDS = ("lesson", "practice", "project", "review")
MAX_LESSONS = 12
MIN_MINUTES = 10
TOTAL_TOLERANCE = 0.3   # total minutes may be within +-30% of the topic's est_hours before scaling
PROJECT_EVERY = 5       # a mini-project after every 5 lessons (heuristic)
GATE_SHARE = 0.8        # share of listed lessons to complete before the topic test opens


def daily_minutes(weekly_hours: float) -> int:
    """The learner's daily study time, assuming 5 study days a week."""
    return max(20, round(float(weekly_hours) * 60 / 5))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:60]


def _queries(topic: dict, focus: str) -> list[str]:
    return [f"{topic['title']} {focus} tutorial"[:120], f"{focus} explained with examples"[:120]]


def heuristic_syllabus(topic: dict, est_hours: float, daily: int) -> list[dict]:
    """One lesson per subtopic (split into parts when it exceeds a day), a mini-project every 5 lessons, and a
    closing practice lesson. Fits MAX_LESSONS."""
    subs = topic["subtopics"] or [{"key": "s0", "title": topic["title"]}]
    total = max(MIN_MINUTES * len(subs), est_hours * 60 * 0.8)  # 20% is left for practice
    share = total / len(subs)
    parts = [max(1, math.ceil(share / daily)) for _ in subs]
    size = lambda n: n + (n - 1) // PROJECT_EVERY + 1  # lessons + mini-projects between them + practice  # noqa: E731
    while size(sum(parts)) > MAX_LESSONS and max(parts) > 1:
        parts[parts.index(max(parts))] -= 1
    lessons: list[dict] = []
    for s, n in zip(subs, parts):
        for part in range(1, n + 1):
            title = s["title"] if n == 1 else f"{s['title']} (part {part})"
            lessons.append({"key": slug(f"{s['key']}_{part}_{s['title']}"), "title": title, "subtopic": s["key"],
                            "objectives": [f"Explain {s['title']} in your own words",
                                           f"Use {s['title']} in a small example",
                                           f"Spot common mistakes with {s['title']}"],
                            "est_minutes": share / n, "kind": "lesson", "search_queries": _queries(topic, s["title"])})
            done = [x for x in lessons if x["kind"] == "lesson"]
            if len(done) % PROJECT_EVERY == 0 and len(done) < sum(parts):
                lessons.append({"key": f"mini_project_{len(done) // PROJECT_EVERY}",
                                "title": f"Mini-project: {topic['title']}", "subtopic": None,
                                "objectives": ["Combine what you learned so far", "Build something small that works",
                                               "Explain your choices"],
                                "est_minutes": daily, "kind": "project", "search_queries": _queries(topic, "project")})
    lessons.append({"key": "practice", "title": f"Practice: {topic['title']}", "subtopic": None,
                    "objectives": ["Apply every subtopic together", "Check your work against the key points",
                                   "Note what to review before the topic test"],
                    "est_minutes": est_hours * 60 * 0.2, "kind": "practice",
                    "search_queries": _queries(topic, "practice exercises")})
    return _finish(lessons[-MAX_LESSONS:] if len(lessons) > MAX_LESSONS else lessons, est_hours, daily)


def _finish(lessons: list[dict], est_hours: float, daily: int) -> list[dict]:
    """Clamp minutes to [MIN_MINUTES, daily], bring the total within tolerance of est_hours, number the days."""
    clamp = lambda m: int(round(min(max(float(m), MIN_MINUTES), daily)))  # noqa: E731
    for x in lessons:
        x["est_minutes"] = clamp(x["est_minutes"])
    target = est_hours * 60
    total = sum(x["est_minutes"] for x in lessons)
    if target > 0 and total and abs(total - target) > TOTAL_TOLERANCE * target:
        factor = target / total
        for x in lessons:
            x["est_minutes"] = clamp(x["est_minutes"] * factor)
    for day, x in enumerate(lessons, 1):
        x["day_index"] = day
    return lessons


def validate_syllabus(proposal: list[dict], topic: dict, est_hours: float, daily: int) -> list[dict]:
    """Check and normalize a DeepDive proposal (subtopic given as a 1-based number). Raises ValueError if unusable."""
    keys = [s["key"] for s in topic["subtopics"]]
    if not proposal or len(proposal) > MAX_LESSONS:
        raise ValueError(f"a syllabus needs 1-{MAX_LESSONS} lessons")
    out, seen = [], set()
    for raw in proposal:
        key = slug(raw.get("key") or raw.get("title", ""))
        if not key or key in seen:
            raise ValueError(f"lesson keys must be unique and non-empty ({key!r})")
        seen.add(key)
        kind = raw.get("kind")
        if kind not in KINDS:
            raise ValueError(f"{key}: unknown kind {kind!r}")
        num = raw.get("subtopic")
        sub = keys[num - 1] if isinstance(num, int) and 1 <= num <= len(keys) else None
        if kind == "lesson" and sub is None:
            raise ValueError(f"{key}: a lesson must teach one of the topic's subtopics")
        objectives = [str(o).strip()[:200] for o in raw.get("objectives") or [] if str(o).strip()]
        queries = [str(q).strip()[:120] for q in raw.get("search_queries") or [] if str(q).strip()]
        if len(objectives) < 3 or len(queries) < 2:
            raise ValueError(f"{key}: needs 3 objectives and 2 search queries")
        minutes = raw.get("est_minutes")
        if not isinstance(minutes, (int, float)) or minutes <= 0:
            raise ValueError(f"{key}: est_minutes must be positive")
        out.append({"key": key, "title": str(raw.get("title", key)).strip()[:120] or key, "subtopic": sub,
                    "objectives": objectives[:3], "est_minutes": minutes, "kind": kind,
                    "search_queries": queries[:2]})
    missing = set(keys) - {x["subtopic"] for x in out if x["kind"] == "lesson"}
    if missing:
        raise ValueError(f"subtopics without a lesson: {sorted(missing)}")
    return _finish(out, est_hours, daily)


def for_status(lessons: list[dict], status: str, weak: list[str]) -> list[dict]:
    """Lessons the learner should do: after a partial skip only weak subtopics' lessons (+ topic-wide ones)."""
    if status != "partial":
        return list(lessons)
    return [x for x in lessons if x["subtopic"] is None or x["subtopic"] in weak]


def gate_at(n_lessons: int) -> int:
    """Completed lessons needed before the topic test opens (80%, at least 1 when there are lessons)."""
    return math.ceil(GATE_SHARE * n_lessons) if n_lessons else 0
