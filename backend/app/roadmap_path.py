"""M8c: a roadmap goal in the same `GET /goals/{id}/path` shape as a MERN track, so both use the same screens
(dashboard, knowledge map, route, credentials). Display only: every state still comes from the M6-M8 rules.

Mapping: a topic is a main-path item (`id` = node id, `concept_id` = topic key). Topic status -> item status:
pending_diagnostic -> available, open/partial -> in_progress, paused -> paused, passed/skipped -> passed (`skipped`
marks a topic tested out). The Path Controller's refreshers linked to a topic are its branch (active while any is
open). `graph` carries the goal's own topics and prerequisites (the frontend no longer needs the MERN file).
"""
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import node_flow
from app.engine import node_assessment as rules
from app.engine.graph_store import active_curriculum, view_for_goal
from app.engine.pacing import pacing_status
from app.models import Certificate, Goal, Node, NodeAttempt, RemedialItem, RemedialLink

ITEM_STATUS = {"locked": "locked", "pending_diagnostic": "available", "open": "in_progress",
               "partial": "in_progress", "paused": "paused", "passed": "passed", "skipped": "passed"}
REFRESHER_STATUS = {"open": "available", "passed": "passed", "pruned": "passed"}


def graph_block(tops: list[dict]) -> dict:
    return {"concepts": [{"id": t["key"], "name": t["title"], "prereqs": list(t["prereqs"]),
                          "priority": t["priority"], "kind": t["kind"], "est_hours": t.get("est_hours"),
                          "week_start": t.get("week_start"), "week_end": t.get("week_end")} for t in tops],
            "targets": [t["key"] for t in tops]}


def track_graph(db: Session, goal: Goal) -> dict:
    """The same block for a MERN track goal, from its stored per-goal graph."""
    view = view_for_goal(db, goal)
    core = set(view.core_concepts())
    return {"concepts": [{"id": c, "name": view.concept_name(c), "prereqs": list(view.prereqs(c)),
                          "priority": "must_have" if c in core else "nice_to_have", "kind": "topic"}
                         for c in view.target_concepts()],
            "targets": list(view.target_concepts())}


def _branch(db: Session, node: Node, status: str) -> list[dict]:
    items = list(db.scalars(select(RemedialItem).join(RemedialLink, RemedialLink.item_id == RemedialItem.id)
                            .where(RemedialLink.node_id == node.id).order_by(RemedialLink.position, RemedialItem.id)))
    if not items:
        return []
    active = status == "paused" and any(i.status == "open" for i in items)
    return [{"id": f"r{node.id}", "depth": 1, "status": "active" if active else "resolved",
             "items": [{"id": f"rem{i.id}", "remedial_id": i.id, "concept_id": i.node_key, "title": i.title,
                        "position": n, "kind": "branch", "refresher_kind": i.kind, "why": i.why,
                        "status": REFRESHER_STATUS.get(i.status, "available"), "pruned": i.status == "pruned",
                        "depth": 1, "branches": []} for n, i in enumerate(items)]}]


def path_out(db: Session, goal: Goal, goal_out, cert_out, today: date | None = None) -> dict:
    tops, states, _ = node_flow.ensure_states(db, goal)
    db.commit()
    cur = active_curriculum(db, goal.id)
    nodes = {n.key: n for n in db.scalars(select(Node).where(Node.curriculum_id == cur.id))}
    best = dict(db.execute(select(NodeAttempt.node_id, func.max(NodeAttempt.score)).where(
        NodeAttempt.goal_id == goal.id, NodeAttempt.remedial_item_id.is_(None), NodeAttempt.score.is_not(None))
        .group_by(NodeAttempt.node_id)).all())
    items, gaps, mastery = [], [], {}
    for pos, t in enumerate(tops):
        status = states[t["key"]].status
        node = nodes[t["key"]]
        branches = _branch(db, node, status)
        items.append({"id": node.id, "node_id": node.id, "concept_id": t["key"], "title": t["title"],
                      "position": pos, "kind": "main", "status": ITEM_STATUS.get(status, "locked"),
                      "topic_status": status, "skipped": status == "skipped", "topic_kind": t["kind"],
                      "priority": t["priority"], "depth": 0, "branches": branches})
        done = status in rules.DONE
        mastery[t["key"]] = {"confidence": float(best.get(node.id, 1.0)) if done else 0.0, "mastered": done}
        for b in branches:
            if b["status"] == "active":
                gaps.append({"branch_id": b["id"], "parent_item_id": node.id, "parent_title": t["title"],
                             "gap_concepts": [i["title"] for i in b["items"] if i["status"] != "passed"]})
    left = [t for t in tops if states[t["key"]].status not in rules.DONE]
    pacing = pacing_status(len(left), goal.deadline, goal.weekly_hours, today or date.today())
    hours = round(sum(float(t.get("est_hours") or 0) for t in left), 1)
    pacing.update(hours_needed=hours, status="on_track" if hours <= pacing["hours_available"] else "behind",
                  progress_pct=round(100 * (len(tops) - len(left)) / len(tops)) if tops else 100)
    certs = db.scalars(select(Certificate).where(Certificate.user_id == goal.user_id))
    return {"goal": goal_out(goal), "version": cur.version, "goal_certificate": node_flow.certificate_cluster(db, goal)[1],
            "pacing": pacing, "items": items, "active_branches": gaps,
            "certificates": [cert_out(c) for c in certs], "mastery": mastery, "graph": graph_block(tops),
            "complete": rules.goal_complete(tops, {k: s.status for k, s in states.items()})}
