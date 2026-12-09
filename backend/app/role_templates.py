"""Role templates: fixed curricula used when no generated one exists (FULL_SPEC 2.2 fallback, M1).

Plan shape (a subset of FULL_SPEC's CurriculumPlan, stored by `graph_store.store_plan`):
    {"role": str, "rationale": str, "nodes": [{"key", "title", "summary", "prereqs"[], "est_hours", "priority",
     "week_start"?, "week_end"?, "subtopics"[]?, "evidence"{}?}]}

M1 ships one template, `mern`, built from the static Lite catalog (`webdev_graph.json`): a goal on a MERN cluster gets
the cluster's concepts (must_have) plus their transitive prerequisites (nice_to_have), one node per concept.
"""
import copy
import json
import re
from functools import lru_cache

from app import config
from app.engine import graph

ROLE_TEMPLATES_DIR = config.DATA_DIR / "role_templates"


def mern_plan(cluster_id: str) -> dict:
    """The Lite path for one MERN cluster as a plan. Raises ValueError for an unknown cluster."""
    if cluster_id not in graph.clusters():
        raise ValueError(f"unknown cluster {cluster_id}")
    own = set(graph.cluster_concepts(cluster_id))
    nodes = [{"key": cid, "title": graph.concept_name(cid), "summary": "", "prereqs": graph.prereqs(cid),
              "est_hours": config.HOURS_PER_ITEM, "priority": "must_have" if cid in own else "nice_to_have",
              "subtopics": [], "evidence": {}}
             for cid in graph.target_concepts(cluster_id)]
    return {"role": graph.clusters()[cluster_id]["name"], "rationale": "MERN role template (Lite catalog).",
            "nodes": nodes}


TEMPLATES = {"mern": mern_plan}


def template_plan(name: str, variant: str) -> dict:
    """Plan from template `name` (e.g. "mern") for `variant` (for mern: the cluster id)."""
    if name not in TEMPLATES:
        raise ValueError(f"unknown role template {name}")
    return TEMPLATES[name](variant)


# --- M3: role templates for free-text roadmap goals (`data/role_templates/*.json`) ---
# File shape: {name, role, aliases[], default_weeks, job_ready, nodes: [{key, title, summary, prereqs[], est_hours,
# priority, kind: topic|project, subtopics[]}]}. `engine/curriculum.validate_curriculum` sizes them to the learner.

@lru_cache(maxsize=1)
def _role_templates() -> dict[str, dict]:
    out = {}
    for f in sorted(ROLE_TEMPLATES_DIR.glob("*.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        out[t["name"]] = t
    return out


def role_templates() -> dict[str, dict]:
    """All role templates by name (deep copies: callers may change them)."""
    return copy.deepcopy(_role_templates())


def role_names() -> list[str]:
    """Learner-facing role names, for 'try one of ...' messages."""
    return [t["role"] for t in _role_templates().values()]


def match_role(text: str) -> str | None:
    """Template name whose alias occurs in `text` as whole words; the longest matching alias wins."""
    low = " " + re.sub(r"[^a-z0-9/+#-]+", " ", (text or "").lower()) + " "
    best, best_len = None, 0
    for name, t in _role_templates().items():
        for alias in t["aliases"]:
            if f" {alias} " in low and len(alias) > best_len:
                best, best_len = name, len(alias)
    return best


def role_plan(name: str) -> dict:
    """A role template as a plan dict (role, rationale, nodes) for `validate_curriculum`."""
    t = role_templates()[name]
    return {"role": t["role"], "rationale": f"Standard {t['role']} roadmap (role template).", "nodes": t["nodes"]}
