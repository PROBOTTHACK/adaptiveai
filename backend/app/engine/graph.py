"""Concept graph algorithms + the static MERN catalog and question bank (read-only JSON).

`Graph` holds one concept graph (ordered concepts with prereqs, plus the goal's own "core" concepts). The module-level
functions below are the static MERN catalog (`webdev_graph.json`), kept for the role template, `/clusters`, the question
bank and Lite callers. Per-goal graphs stored in the DB are `graph_store.GraphView`, a `Graph` with the same methods.
"""
import json
from functools import lru_cache

from app.config import DATA_DIR


class Graph:
    """An acyclic concept graph. `concepts`: {id: {"id", "name", "prereqs"[]}} in a stable order (ties in topo order
    follow it). `core`: the goal's own concepts (certified; never dropped by a plan)."""

    def __init__(self, concepts: dict[str, dict], core: list[str] | None = None):
        self._concepts = concepts
        self._core = list(core or [])

    def concepts(self) -> dict[str, dict]:
        """{concept_id: concept} in stored order."""
        return self._concepts

    def concept_name(self, concept_id: str) -> str:
        return self._concepts[concept_id]["name"]

    def prereqs(self, concept_id: str) -> list[str]:
        """Direct prerequisites, in stored order."""
        return list(self._concepts[concept_id]["prereqs"])

    def ancestors(self, concept_id: str) -> set[str]:
        """All transitive prerequisites of a concept."""
        out: set[str] = set()
        stack = self.prereqs(concept_id)
        while stack:
            p = stack.pop()
            if p not in out:
                out.add(p)
                stack.extend(self.prereqs(p))
        return out

    def preferred_order(self, concept_ids: list[str]) -> list[str]:
        """Order `concept_ids` as given, but move each concept after all of its (transitive) prerequisites in the list."""
        wanted = set(concept_ids)
        done: list[str] = []
        while len(done) < len(concept_ids):
            placed = set(done)
            done.append(next(c for c in concept_ids if c not in placed and self.ancestors(c) & wanted <= placed))
        return done

    def core_concepts(self) -> list[str]:
        """The goal's own concepts (Lite: the cluster's concepts; Full: must_have nodes)."""
        return list(self._core)

    def closure(self, concept_ids) -> list[str]:
        """`concept_ids` plus all transitive prerequisites, topologically ordered."""
        seen: set[str] = set()
        stack = list(concept_ids)
        while stack:
            cid = stack.pop()
            if cid not in seen:
                seen.add(cid)
                stack.extend(self.prereqs(cid))
        return self.topo_order(seen)

    def topo_order(self, concept_ids) -> list[str]:
        """Prerequisites first; ties broken by stored order so the result is deterministic."""
        wanted = set(concept_ids)
        done: list[str] = []
        placed: set[str] = set()
        while len(done) < len(wanted):
            for cid in self._concepts:
                if cid in wanted and cid not in placed and all(p in placed or p not in wanted for p in self.prereqs(cid)):
                    done.append(cid)
                    placed.add(cid)
                    break
            else:
                raise ValueError("cycle in concept graph")
        return done


# --- static MERN catalog (role template source, /clusters, question bank) ---

@lru_cache
def _graph() -> dict:
    return json.loads((DATA_DIR / "webdev_graph.json").read_text(encoding="utf-8"))


@lru_cache
def catalog() -> Graph:
    """The whole static MERN catalog as a Graph (no core concepts)."""
    return Graph({c["id"]: c for c in _graph()["concepts"]})


@lru_cache
def question_bank() -> dict[str, list[dict]]:
    """{concept_id: [question, ...]} with correct answers (server only)."""
    return json.loads((DATA_DIR / "question_bank.json").read_text(encoding="utf-8"))


def concepts() -> dict[str, dict]:
    """{concept_id: concept} in file order."""
    return catalog().concepts()


def clusters() -> dict[str, dict]:
    """{cluster_id: cluster}."""
    return {c["id"]: c for c in _graph()["clusters"]}


def concept_name(concept_id: str) -> str:
    return catalog().concept_name(concept_id)


def prereqs(concept_id: str) -> list[str]:
    """Direct prerequisites, in file order."""
    return catalog().prereqs(concept_id)


def ancestors(concept_id: str) -> set[str]:
    """All transitive prerequisites of a concept."""
    return catalog().ancestors(concept_id)


def preferred_order(concept_ids: list[str]) -> list[str]:
    """Order `concept_ids` as given, but move each concept after all of its (transitive) prerequisites in the list."""
    return catalog().preferred_order(concept_ids)


def cluster_concepts(cluster_id: str) -> list[str]:
    return list(clusters()[cluster_id]["concepts"])


def target_concepts(cluster_id: str) -> list[str]:
    """Cluster concepts plus all transitive prerequisites, topologically ordered."""
    return catalog().closure(cluster_concepts(cluster_id))


def topo_order(concept_ids) -> list[str]:
    """Prerequisites first; ties broken by file order so the result is deterministic."""
    return catalog().topo_order(concept_ids)
