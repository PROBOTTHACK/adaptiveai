"""Placeholder questions (mock mode only): deterministic MCQs built from a topic's own title and subtopic titles, so the
whole loop (diagnostic -> learn -> gate -> branch -> merge -> certificate) runs offline for a roadmap topic that has no
hand-written bank, role-pack bank or generated pool yet. They check that the learner knows what the topic covers, not
the subject itself; the UI labels them, and live mode replaces them with generated + verified questions.
Same format as `data/node_banks`; grading and every rule stay the same.
"""
import hashlib
import random

SOURCE = "placeholder"
EXPLAIN = "Placeholder question (mock mode): real questions for this topic are written and checked by the AI in live mode."
OTHER_SUBJECTS = ["Sourdough bread baking", "Medieval poetry metres", "Ocean tide tables", "Opera stage lighting",
                  "Beekeeping in winter", "Origami crane folding", "Mountain glacier formation", "Chess opening theory",
                  "Watercolour landscape washes", "Ancient Roman aqueducts", "Vintage car restoration",
                  "Bonsai pruning seasons"]
FALSE_FACTS = ["It belongs to a different career path, not this roadmap.", "It is never studied in this roadmap.",
               "It only appears after the final certificate."]


def _rng(*parts: str) -> random.Random:
    return random.Random(int(hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12], 16))


def _mcq(qid: str, sub: str, question: str, correct: str, wrong: list[str], rng: random.Random) -> dict:
    options = [correct, *wrong[:3]]
    rng.shuffle(options)
    return {"id": qid, "subtopic": sub, "question": question, "options": options,
            "correct_index": options.index(correct), "explanation": EXPLAIN}


def for_topic(topic: dict) -> list[dict]:
    """Three questions per subtopic, stable for the same topic (ids `<key>_ph<n>`)."""
    title, key = topic["title"], topic["key"]
    subs = topic.get("subtopics") or [{"key": "s0", "title": title}]
    out: list[dict] = []
    for s in subs:
        rng = _rng(key, s["key"])
        others = [o for o in OTHER_SUBJECTS if o.lower() not in (s["title"].lower(), title.lower())]
        rng.shuffle(others)
        n = len(out)
        out.append(_mcq(f"{key}_ph{n + 1}", s["key"], f'Which of these is part of the topic "{title}"?',
                        s["title"], others, rng))
        out.append(_mcq(f"{key}_ph{n + 2}", s["key"], f'In this roadmap, "{s["title"]}" is studied as part of...',
                        title, others[3:], rng))
        out.append(_mcq(f"{key}_ph{n + 3}", s["key"], f'Which statement about "{s["title"]}" is true here?',
                        f"It is one of the subtopics of {title}.", FALSE_FACTS, rng))
    return out
