"""Per-goal concept graph in the DB (FULL_SPEC section 4, M1).

`store_plan` checks a plan's graph and saves it as a new active curriculum version; `GraphView` reads a goal's active
curriculum and offers the same methods as `engine/graph.py` (it is a `graph.Graph`). The engine uses `view_for_goal`.
No LLM in here.
"""
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import role_templates
from app.engine.graph import Graph
from app.models import Curriculum, Goal, Node, NodeEdge, Subtopic

PRIORITIES = ("must_have", "nice_to_have")


def check_plan(plan: dict) -> None:
    """Structural checks every stored graph must pass (the full M3 `validate_curriculum` builds on this).
    Raises ValueError: no nodes, empty/duplicate keys, bad priority, unknown or self prereq, cycle, no must_have."""
    nodes = plan.get("nodes") or []
    if not nodes:
        raise ValueError("plan has no nodes")
    keys = [n.get("key") for n in nodes]
    if any(not isinstance(k, str) or not k.strip() for k in keys):
        raise ValueError("every node needs a non-empty key")
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate node keys")
    known = set(keys)
    for n in nodes:
        if n.get("priority", "must_have") not in PRIORITIES:
            raise ValueError(f"{n['key']}: bad priority {n.get('priority')!r}")
        for p in n.get("prereqs", []):
            if p not in known or p == n["key"]:
                raise ValueError(f"{n['key']}: unknown prereq {p}")
        subs = [s.get("key") if isinstance(s, dict) else s for s in n.get("subtopics", [])]
        if len(set(subs)) != len(subs):
            raise ValueError(f"{n['key']}: duplicate subtopics")
    if not any(n.get("priority", "must_have") == "must_have" for n in nodes):
        raise ValueError("plan has no must_have node")
    Graph({n["key"]: {"id": n["key"], "name": n.get("title", n["key"]), "prereqs": n.get("prereqs", [])}
           for n in nodes}).topo_order(known)  # raises ValueError on a cycle


def _subtopic(s, i: int) -> tuple[str, str]:
    if isinstance(s, dict):
        return s["key"], s.get("title", s["key"])
    return f"s{i}", str(s)


def store_plan(db: Session, goal_id: int, plan: dict, source: str) -> Curriculum:
    """Save `plan` as the goal's new active curriculum (version = previous + 1; older versions become inactive)."""
    check_plan(plan)
    version = (db.scalar(select(func.max(Curriculum.version)).where(Curriculum.goal_id == goal_id)) or 0) + 1
    db.execute(update(Curriculum).where(Curriculum.goal_id == goal_id).values(active=False))
    cur = Curriculum(goal_id=goal_id, version=version, role=plan.get("role", "")[:120],
                     rationale=plan.get("rationale", "")[:2000], source=source[:60], active=True,
                     warnings=list(plan.get("warnings") or []))
    db.add(cur)
    db.flush()
    ids: dict[str, int] = {}
    for pos, n in enumerate(plan["nodes"]):
        node = Node(curriculum_id=cur.id, key=n["key"], title=n.get("title", n["key"])[:120],
                    summary=n.get("summary", "")[:300], est_hours=float(n.get("est_hours", 0)),
                    priority=n.get("priority", "must_have"), week_start=n.get("week_start"),
                    week_end=n.get("week_end"), evidence=n.get("evidence") or {}, position=pos,
                    kind=n.get("kind", "topic"))
        db.add(node)
        db.flush()
        ids[n["key"]] = node.id
        for i, s in enumerate(n.get("subtopics", [])):
            key, title = _subtopic(s, i)
            db.add(Subtopic(node_id=node.id, key=key, title=title[:120], position=i))
    for n in plan["nodes"]:
        for i, p in enumerate(dict.fromkeys(n.get("prereqs", []))):
            db.add(NodeEdge(node_id=ids[n["key"]], prereq_node_id=ids[p], position=i))
    db.flush()
    return cur


def active_curriculum(db: Session, goal_id: int) -> Curriculum | None:
    return db.scalar(select(Curriculum).where(Curriculum.goal_id == goal_id, Curriculum.active)
                     .order_by(Curriculum.version.desc()).limit(1))


class GraphView(Graph):
    """A goal's active curriculum as a concept graph. Concept ids are node keys; core concepts are must_have nodes.
    Same interface as `engine/graph.py` (cluster arguments are accepted and ignored: the goal defines its graph)."""

    def __init__(self, db: Session, goal_id: int):
        cur = active_curriculum(db, goal_id)
        if cur is None:
            raise LookupError(f"goal {goal_id} has no curriculum")
        self.goal_id, self.curriculum = goal_id, cur
        nodes = list(db.scalars(select(Node).where(Node.curriculum_id == cur.id).order_by(Node.position)))
        by_id = {n.id: n.key for n in nodes}
        pre: dict[str, list[str]] = {n.key: [] for n in nodes}
        edges = db.execute(select(NodeEdge.node_id, NodeEdge.prereq_node_id).join(Node, Node.id == NodeEdge.node_id)
                           .where(Node.curriculum_id == cur.id).order_by(NodeEdge.node_id, NodeEdge.position))
        for node_id, prereq_id in edges:
            pre[by_id[node_id]].append(by_id[prereq_id])
        subs: dict[int, list[str]] = {n.id: [] for n in nodes}
        for s in db.scalars(select(Subtopic).where(Subtopic.node_id.in_(by_id)).order_by(Subtopic.position)):
            subs[s.node_id].append(s.key)
        super().__init__(
            {n.key: {"id": n.key, "node_id": n.id, "name": n.title, "prereqs": pre[n.key],
                     "priority": n.priority, "est_hours": n.est_hours, "subtopics": subs[n.id]} for n in nodes},
            [n.key for n in nodes if n.priority == "must_have"])

    def cluster_concepts(self, cluster_id: str | None = None) -> list[str]:
        """Lite name for `core_concepts` (must_have nodes)."""
        return self.core_concepts()

    def target_concepts(self, cluster_id: str | None = None) -> list[str]:
        """Every node of the curriculum, prerequisites first."""
        return self.topo_order(self.concepts())

    def node_subtopics(self, key: str) -> list[str]:
        """Subtopic keys of a node, in order (Full's counterpart of cluster_concepts)."""
        return list(self.concepts()[key]["subtopics"])


def store_template(db: Session, goal: Goal) -> Curriculum:
    """Store the MERN role template for the goal's cluster (Lite goals)."""
    return store_plan(db, goal.id, role_templates.template_plan("mern", goal.cluster_id), "template:mern")


def view_for_goal(db: Session, goal: Goal | int) -> GraphView:
    """The goal's graph. A track goal without a curriculum (created before M1) gets the MERN template stored first;
    a roadmap goal always has one (LookupError otherwise)."""
    goal = db.get(Goal, goal) if isinstance(goal, int) else goal
    if active_curriculum(db, goal.id) is None and goal.kind != "roadmap":
        store_template(db, goal)
    return GraphView(db, goal.id)
