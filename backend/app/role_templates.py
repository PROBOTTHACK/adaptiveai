"""Role templates: fixed curricula used when no generated one exists (FULL_SPEC 2.2 fallback, M1).

Plan shape (a subset of FULL_SPEC's CurriculumPlan, stored by `graph_store.store_plan`):
    {"role": str, "rationale": str, "nodes": [{"key", "title", "summary", "prereqs"[], "est_hours", "priority",
     "week_start"?, "week_end"?, "subtopics"[]?, "evidence"{}?}]}

M1 ships one template, `mern`, built from the static Lite catalog (`webdev_graph.json`): a goal on a MERN cluster gets
the cluster's concepts (must_have) plus their transitive prerequisites (nice_to_have), one node per concept.
"""
from app import config
from app.engine import graph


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
