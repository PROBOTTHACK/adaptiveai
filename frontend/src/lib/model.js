// Pure view models for GET /goals/{id}/path, shared by MERN tracks and AI-built roadmaps (M8c): the goal's graph comes
// with the response (lib/graph.js adds the MERN catalog as the fallback). Display only: the backend decides every state.
export const ACTIONABLE = ["available", "in_progress"];
const DONE = new Set(["known", "mastered"]);
export const isDone = (state) => DONE.has(state);

/**
 * A graph object over `concepts` ([{id, name, prereqs, group?}], in the server's order): name/prereqs/unlocks/
 * ancestors/topoOrder/levels for one goal. Unknown ids read as their own name with no prerequisites.
 */
export function makeGraph(concepts) {
  const byId = Object.fromEntries(concepts.map((c) => [c.id, c]));
  const order = concepts.map((c) => c.id);
  const name = (id) => byId[id]?.name ?? id;
  const pre = (id) => byId[id]?.prereqs ?? [];
  const unl = (id, within) => within.filter((c) => pre(c).includes(id));
  const topo = (ids) => {
    const wanted = new Set(ids);
    const extra = [...wanted].filter((id) => !(id in byId));
    const out = [];
    const placed = new Set();
    const all = [...order, ...extra];
    while (out.length < wanted.size) {
      const next = all.find((id) => wanted.has(id) && !placed.has(id) && pre(id).every((p) => placed.has(p) || !wanted.has(p)));
      if (!next) throw new Error("cycle in concept graph");
      out.push(next);
      placed.add(next);
    }
    return out;
  };
  const anc = (id, within) => {
    const set = new Set(within);
    const out = new Set();
    const stack = [...pre(id)];
    while (stack.length) {
      const p = stack.pop();
      if (set.has(p) && !out.has(p)) {
        out.add(p);
        stack.push(...pre(p));
      }
    }
    return out;
  };
  const lv = (ids) => {
    const set = new Set(ids);
    const ord = topo(ids);
    const level = {};
    for (const id of ord) level[id] = Math.max(-1, ...pre(id).filter((p) => set.has(p)).map((p) => level[p])) + 1;
    const cols = [];
    for (const id of ord) (cols[level[id]] ||= []).push(id);
    const slot = {};
    const index = () => cols.forEach((col) => col.forEach((id, i) => (slot[id] = i - (col.length - 1) / 2)));
    index();
    const bary = (id) => {
      const ps = pre(id).filter((p) => set.has(p));
      return ps.length ? ps.reduce((sum, p) => sum + slot[p], 0) / ps.length : 0;
    };
    for (let pass = 0; pass < 2; pass++) {
      for (const col of cols.slice(1)) {
        col.sort((a, b) => bary(a) - bary(b));
        index();
      }
    }
    return cols;
  };
  return { byId, order, name, prereqs: pre, unlocks: unl, ancestors: anc, topoOrder: topo, levels: lv, group: (id) => byId[id]?.group ?? "" };
}

/** Graph object of a path response's own `graph` block, or null when it has none. */
export function ownGraph(path) {
  const concepts = path?.graph?.concepts;
  return concepts?.length ? makeGraph(concepts.map((c) => ({ ...c, group: c.priority === "nice_to_have" ? "Optional" : "Core" }))) : null;
}

/** The certificate this goal earns, if issued (roadmaps: per role, so `goal_certificate` names its cluster). */
export function goalCertificate(path) {
  const want = path.goal_certificate ?? path.goal.cluster_id;
  return path.certificates.find((c) => c.cluster_id === want) ?? null;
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

/** View model of a path response over `graph` (a makeGraph object) and its `targets` (concept ids, in order). */
export function modelOf(path, graph, targets) {
  const conceptName = graph.name;
  const prereqs = graph.prereqs;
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
      state = item ? (item.skipped ? "known" : "mastered") : path.mastery[id]?.mastered ? "known" : "locked";
    }
    nodes[id] = {
      id,
      name: conceptName(id),
      state,
      item,
      gap: open ? { depth: open.lane.depth, branch: open.lane } : null,
      skipped: its.some((i) => i.skipped) || (path.goal.diagnostic_done && !onMain.has(id)),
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

  const kind = path.goal.kind === "roadmap" ? "roadmap" : "track";
  return { path, kind, graph, targets, nodes, edges, items, itemById, branches, resume, counts, perItemHours };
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
  const g = model.graph;
  const req = g
    .prereqs(item.concept_id)
    .filter((p) => model.nodes[p])
    .map(g.name);
  return req.length ? `Next on your path. Builds on ${req.join(" and ")}.` : "Next on your path. No prerequisites needed.";
}

/** Events that demonstrably happened, in the engine's causal order. Only certificates carry dates. */
export function journey(path, model) {
  const conceptName = model.graph.name;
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
  [goalCertificate(path)]
    .filter(Boolean)
    .forEach((c) => ev.push({ kind: "certificate", title: `Certificate issued: ${c.cluster_name}`, date: c.issued_at }));
  return ev;
}
