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


def ancestors(concept_id: str) -> set[str]:
    """All transitive prerequisites of a concept."""
    out: set[str] = set()
    stack = prereqs(concept_id)
    while stack:
        p = stack.pop()
        if p not in out:
            out.add(p)
            stack.extend(prereqs(p))
    return out


def preferred_order(concept_ids: list[str]) -> list[str]:
    """Order `concept_ids` as given, but move each concept after all of its (transitive) prerequisites in the list."""
    wanted = set(concept_ids)
    done: list[str] = []
    while len(done) < len(concept_ids):
        placed = set(done)
        done.append(next(c for c in concept_ids if c not in placed and ancestors(c) & wanted <= placed))
    return done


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
