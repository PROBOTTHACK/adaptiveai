"""Concept graph and question bank loaded from the provided JSON (read-only)."""
import json
from functools import lru_cache

from app.config import DATA_DIR


@lru_cache
def _graph() -> dict:
    return json.loads((DATA_DIR / "webdev_graph.json").read_text(encoding="utf-8"))


@lru_cache
def question_bank() -> dict[str, list[dict]]:
    """{concept_id: [question, ...]} with correct answers (server only)."""
    return json.loads((DATA_DIR / "question_bank.json").read_text(encoding="utf-8"))


def concepts() -> dict[str, dict]:
    """{concept_id: concept} in file order."""
    return {c["id"]: c for c in _graph()["concepts"]}


def clusters() -> dict[str, dict]:
    """{cluster_id: cluster}."""
    return {c["id"]: c for c in _graph()["clusters"]}


def concept_name(concept_id: str) -> str:
    return concepts()[concept_id]["name"]


def prereqs(concept_id: str) -> list[str]:
    """Direct prerequisites, in file order."""
    return list(concepts()[concept_id]["prereqs"])


def cluster_concepts(cluster_id: str) -> list[str]:
    return list(clusters()[cluster_id]["concepts"])


def target_concepts(cluster_id: str) -> list[str]:
    """Cluster concepts plus all transitive prerequisites, topologically ordered."""
    seen: set[str] = set()
    stack = cluster_concepts(cluster_id)
    while stack:
        cid = stack.pop()
        if cid not in seen:
            seen.add(cid)
            stack.extend(prereqs(cid))
    return topo_order(seen)


def topo_order(concept_ids) -> list[str]:
    """Prerequisites first; ties broken by file order so the result is deterministic."""
    wanted = set(concept_ids)
    order = list(concepts())
    done: list[str] = []
    placed: set[str] = set()
    while len(done) < len(wanted):
        for cid in order:
            if cid in wanted and cid not in placed and all(p in placed or p not in wanted for p in prereqs(cid)):
                done.append(cid)
                placed.add(cid)
                break
        else:
            raise ValueError("cycle in concept graph")
    return done
