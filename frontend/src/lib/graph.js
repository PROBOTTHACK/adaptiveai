// Concept graph (build-time import of the backend's data file) and view models derived from GET /goals/{id}/path.
// Display only: the backend grades and decides every state change; nothing here is sent back.
import raw from "../../../backend/app/data/webdev_graph.json";

export const CONCEPTS = Object.fromEntries(raw.concepts.map((c) => [c.id, c]));
export const CLUSTERS = Object.fromEntries(raw.clusters.map((c) => [c.id, c]));
export const ALL_CONCEPTS = raw.concepts.map((c) => c.id);
export const ACTIONABLE = ["available", "in_progress"];
const DONE = new Set(["known", "mastered"]);

export const conceptName = (id) => CONCEPTS[id]?.name ?? id;
export const prereqs = (id) => CONCEPTS[id]?.prereqs ?? [];
export const clusterName = (id) => CLUSTERS[CONCEPTS[id]?.cluster]?.name ?? "";
export const unlocks = (id, within) => within.filter((c) => prereqs(c).includes(id));
export const isDone = (state) => DONE.has(state);

/** Prerequisites first; ties broken by file order (mirrors engine/graph.py). */
export function topoOrder(ids) {
  const wanted = new Set(ids);
  const done = [];
  const placed = new Set();
  while (done.length < wanted.size) {
    const next = ALL_CONCEPTS.find(
      (id) => wanted.has(id) && !placed.has(id) && prereqs(id).every((p) => placed.has(p) || !wanted.has(p))
    );
    if (!next) throw new Error("cycle in concept graph");
    done.push(next);
    placed.add(next);
  }
  return done;
}

/** Cluster concepts plus all transitive prerequisites (mirrors engine/graph.py target_concepts). */
export function targetConcepts(clusterId) {
  const seen = new Set();
  const stack = [...(CLUSTERS[clusterId]?.concepts ?? [])];
  while (stack.length) {
    const id = stack.pop();
    if (!seen.has(id)) {
      seen.add(id);
      stack.push(...prereqs(id));
    }
  }
  return topoOrder(seen);
}

export function ancestors(id, within) {
  const set = new Set(within);
  const out = new Set();
  const stack = [...prereqs(id)];
  while (stack.length) {
    const p = stack.pop();
    if (set.has(p) && !out.has(p)) {
      out.add(p);
      stack.push(...prereqs(p));
    }
  }
  return out;
}

/** Columns by longest dependency depth, rows ordered by parent barycenter to reduce edge crossings. */
export function levels(ids) {
  const set = new Set(ids);
  const order = topoOrder(ids);
  const level = {};
  for (const id of order) level[id] = Math.max(-1, ...prereqs(id).filter((p) => set.has(p)).map((p) => level[p])) + 1;
  const cols = [];
  for (const id of order) (cols[level[id]] ||= []).push(id);
  const slot = {};
  const index = () => cols.forEach((col) => col.forEach((id, i) => (slot[id] = i - (col.length - 1) / 2)));
  index();
  const bary = (id) => {
    const ps = prereqs(id).filter((p) => set.has(p));
    return ps.length ? ps.reduce((s, p) => s + slot[p], 0) / ps.length : 0;
  };
  for (let pass = 0; pass < 2; pass++) {
    for (const col of cols.slice(1)) {
      col.sort((a, b) => bary(a) - bary(b));
      index();
    }
  }
  return cols;
}

/** Flatten nested items/branches; each item gets `lane` (its branch record, or null on the main path). */
export function flatten(items, lane = null, out = { items: [], branches: [] }) {
  for (const item of items) {
    out.items.push({ ...item, lane });
    for (const b of item.branches) {
      const rec = { ...b, parentItem: item };
      out.branches.push(rec);
      flatten(b.items, rec, out);
    }
  }
  return out;
}

export function buildModel(path) {
  const targets = targetConcepts(path.goal.cluster_id);
  const { items, branches } = flatten(path.items);
  const itemById = Object.fromEntries(items.map((i) => [i.id, i]));
  const byConcept = {};
  items.forEach((i) => (byConcept[i.concept_id] ||= []).push(i));
  const onMain = new Set(path.items.map((i) => i.concept_id));

  const nodes = {};
  for (const id of targets) {
    const its = byConcept[id] || [];
    const open = its.find((i) => i.lane?.status === "active" && i.status !== "passed");
    let state = "locked";
    let item = null;
    for (const s of ["paused", "in_progress", "available", "locked"]) {
      if (!item) {
        item = its.find((i) => i.status === s) || null;
        if (item) state = s;
      }
    }
    if (!item) {
      item = its.find((i) => i.status === "passed") || null;
      state = item ? "mastered" : path.mastery[id]?.mastered ? "known" : "locked";
    }
    nodes[id] = {
      id,
      name: conceptName(id),
      state,
      item,
      gap: open ? { depth: open.lane.depth, branch: open.lane } : null,
      skipped: path.goal.diagnostic_done && !onMain.has(id),
      remediated: its.some((i) => i.lane && i.status === "passed"),
    };
  }

  const edges = [];
  for (const to of targets) {
    for (const from of prereqs(to)) {
      if (!nodes[from]) continue;
      const via = branches.filter((b) => b.parentItem.concept_id === to && b.items.some((i) => i.concept_id === from));
      const active = via.find((b) => b.status === "active");
      const kind = active
        ? "remediation"
        : via.length
          ? "merged"
          : isDone(nodes[from].state)
            ? isDone(nodes[to].state)
              ? "done"
              : "open"
            : "pending";
      edges.push({ from, to, kind, depth: (active ?? via[0])?.depth });
    }
  }

  // Only the deepest open lane can move (parents are paused), so the deepest actionable item is the one to resume.
  const rank = (i) => (i.status === "in_progress" ? 0 : 1);
  const resume =
    items.filter((i) => ACTIONABLE.includes(i.status)).sort((a, b) => b.depth - a.depth || rank(a) - rank(b))[0] ?? null;

  const counts = {};
  targets.forEach((id) => (counts[nodes[id].state] = (counts[nodes[id].state] || 0) + 1));
  const { remaining_items, hours_needed } = path.pacing;
  const perItemHours = remaining_items ? hours_needed / remaining_items : null;

  return { path, targets, nodes, edges, items, itemById, branches, resume, counts, perItemHours };
}

/** Chain from the main-path item down to `item` through its refresher lanes. */
export function lineage(model, item) {
  const chain = [item];
  let it = item;
  while (it?.lane) {
    it = model.itemById[it.lane.parentItem.id];
    if (it) chain.unshift(it);
  }
  return chain;
}

/** Actionable item inside branch `branchId` (including nested refreshers), deepest first. */
export function actionInBranch(model, branchId) {
  return (
    model.items
      .filter((i) => ACTIONABLE.includes(i.status) && lineage(model, i).some((x) => x.lane?.id === branchId))
      .sort((a, b) => b.depth - a.depth)[0] ?? null
  );
}

export function resumeReason(model, item) {
  if (item.lane) return `Closing a gap for “${item.lane.parentItem.title}”. Pass it to return there.`;
  if (item.status === "in_progress" && item.branches.some((b) => b.status === "resolved"))
    return "Your refresher merged back. Retake this module's assessment to move on.";
  const req = prereqs(item.concept_id)
    .filter((p) => model.nodes[p])
    .map(conceptName);
  return req.length ? `Next on your path. Builds on ${req.join(" and ")}.` : "Next on your path. No prerequisites needed.";
}

/** Events that demonstrably happened, in the engine's causal order. Only certificates carry dates. */
export function journey(path, model) {
  const ev = [];
  // Off the main path: recognised by the diagnostic (confidence 1.0), or left out by a personalised plan.
  const off = model.targets.filter((id) => model.nodes[id].skipped);
  const skipped = off.filter((id) => (path.mastery[id]?.confidence ?? 0) >= 1);
  const planned = off.filter((id) => !skipped.includes(id));
  const detail = [
    skipped.length && `Skipped: ${skipped.map(conceptName).join(", ")}`,
    planned.length && `Left out by your personalised plan: ${planned.map(conceptName).join(", ")}`,
  ].filter(Boolean);
  if (path.goal.diagnostic_done)
    ev.push({
      kind: "diagnostic",
      title: `Diagnostic recognised ${skipped.length} of ${model.targets.length} concepts`,
      detail: detail.length ? detail.join(" · ") : "Every concept went onto your path",
    });
  const walk = (items) =>
    items.forEach((it) => {
      it.branches.forEach((b) => {
        const gaps = [...new Set(b.items.map((i) => conceptName(i.concept_id)))];
        ev.push({
          kind: "branch",
          title: `Gap found in ${gaps.join(", ")}`,
          detail: `“${it.title}” paused · refresher opened at depth ${b.depth}`,
        });
        walk(b.items);
        if (b.status === "resolved")
          ev.push({ kind: "merge", title: `Merged back into “${it.title}”`, detail: "Refresher complete, module resumed" });
      });
      if (it.status === "passed")
        ev.push({
          kind: "passed",
          title: `Passed “${it.title}”`,
          detail: it.kind === "branch" ? `Refresher module · depth ${it.depth}` : `Module ${it.position + 1} of ${path.items.length}`,
        });
    });
  walk(path.items);
  if (path.goal.status === "completed") ev.push({ kind: "complete", title: "Goal completed", detail: path.goal.cluster_name });
  path.certificates
    .filter((c) => c.cluster_id === path.goal.cluster_id)
    .forEach((c) => ev.push({ kind: "certificate", title: `Certificate issued: ${c.cluster_name}`, date: c.issued_at }));
  return ev;
}
