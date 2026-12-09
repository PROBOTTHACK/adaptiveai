"""Skill counting over web sources (FULL_SPEC section 8, M5). Pure Python, no LLM, no network.

`data/skill_aliases.json` maps canonical skills to aliases. A source "mentions" a skill when any alias appears as a whole
word/phrase (case-insensitive), so "go" never matches "google". Evidence on a roadmap node is always computed here from
the fetched sources, never taken from an LLM: `{mentioned_in, of, sources}`.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

ALIASES_PATH = Path(__file__).resolve().parent.parent / "data" / "skill_aliases.json"
MAX_NODE_SOURCES = 3


@lru_cache
def _dictionary() -> dict:
    return json.loads(ALIASES_PATH.read_text(encoding="utf-8"))


def _pattern(alias: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(alias.lower()) + r"(?![a-z0-9])")


@lru_cache
def _patterns() -> dict[str, list[re.Pattern]]:
    return {k: [_pattern(a) for a in s["aliases"]] for k, s in _dictionary()["skills"].items()}


def skill_label(skill: str) -> str:
    return _dictionary()["skills"][skill]["label"]


def skills_in(text: str) -> set[str]:
    """Canonical skills mentioned in `text`."""
    low = (text or "").lower()
    return {k for k, pats in _patterns().items() if any(p.search(low) for p in pats)}


def node_skills(node: dict) -> set[str]:
    """A node's skills: pinned for role-template keys, else matched in its title and key (subtopics are too noisy)."""
    pinned = _dictionary()["nodes"].get(node.get("key", ""))
    if pinned:
        return set(pinned)
    return skills_in(f"{node.get('title', '')} {str(node.get('key', '')).replace('_', ' ')}")


def count_skills(docs: list[dict]) -> dict[str, int]:
    """{skill: number of docs mentioning it}, most mentioned first. A doc is {url, title, content}."""
    counts: dict[str, int] = {}
    for d in docs:
        for k in skills_in(f"{d.get('title', '')}\n{d.get('content', '')}"):
            counts[k] = counts.get(k, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def attach_evidence(plan: dict, docs: list[dict]) -> dict:
    """Return a copy of `plan` whose nodes carry evidence counted from `docs` (any evidence already there is replaced).
    Projects and nodes without a known skill get {} (no claim)."""
    found = [(d, skills_in(f"{d.get('title', '')}\n{d.get('content', '')}")) for d in docs]
    nodes = []
    for n in plan.get("nodes", []):
        n = {**n, "evidence": {}}
        wanted = node_skills(n)
        if docs and wanted and n.get("kind", "topic") != "project":
            hits = [d for d, skills in found if skills & wanted]
            n["evidence"] = {"mentioned_in": len(hits), "of": len(docs),
                             "sources": [d["url"] for d in hits[:MAX_NODE_SOURCES]]}
        nodes.append(n)
    return {**plan, "nodes": nodes}


def frequency_table(counts: dict[str, int], of: int, limit: int = 30) -> str:
    """Counts as plain lines for a prompt ("Python: 9 of 10"). Only dictionary labels, never source text."""
    return "\n".join(f"- {skill_label(k)}: {n} of {of}" for k, n in list(counts.items())[:limit])
