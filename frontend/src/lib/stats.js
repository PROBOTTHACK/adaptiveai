// Dashboard figures derived from a path model (lib/graph.js buildModel). Display only; pure and graph-free so Node can
// test it. Concept names come in through `nameOf`.
import { HOURS_PER_ITEM } from "./rules.js";

/** Concepts done (known from the diagnostic or mastered) out of all target concepts. */
export function progress(model) {
  const total = model.targets.length;
  const done = (model.counts.known || 0) + (model.counts.mastered || 0);
  return { done, total, ratio: total ? done / total : 1 };
}

/** How the path adapted: concept counts per bucket, in display order. */
export function pathMix(model) {
  const c = model.counts;
  return [
    { key: "known", n: c.known || 0, label: "Tested out" },
    { key: "mastered", n: c.mastered || 0, label: "Mastered" },
    { key: "active", n: (c.in_progress || 0) + (c.available || 0) + (c.paused || 0), label: "In progress / paused" },
    { key: "locked", n: c.locked || 0, label: "Locked" },
  ];
}

/** Concepts the diagnostic took off the path, and the module hours that saved. */
export function skipped(model) {
  const n = model.targets.filter((id) => model.nodes[id].skipped).length;
  return { n, hours: n * HOURS_PER_ITEM };
}

/**
 * Passed main-path modules with the best score recorded for their concept (the API keeps no attempt history, only
 * mastery confidence), plus the average.
 */
export function moduleScores(model) {
  const rows = model.path.items
    .filter((i) => i.status === "passed")
    .map((i) => ({
      id: i.id,
      title: i.title,
      score: model.path.mastery[i.concept_id]?.confidence ?? 0,
      afterDetour: i.branches.some((b) => b.status === "resolved"),
    }));
  const average = rows.length ? rows.reduce((s, r) => s + r.score, 0) / rows.length : null;
  return { rows, average };
}

/** Every refresher branch: which module it paused, the gap concepts, and how many refresher modules are left. */
export function detours(model, nameOf) {
  return model.branches.map((b) => ({
    id: b.id,
    depth: b.depth,
    active: b.status === "active",
    from: b.parentItem.title,
    gaps: [...new Set(b.items.map((i) => nameOf(i.concept_id)))],
    left: b.items.filter((i) => i.status !== "passed").length,
  }));
}

/** Pace from GET /path pacing: share of the available time the remaining work needs. */
export function pace(pacing) {
  const ratio = pacing.hours_available > 0 ? pacing.hours_needed / pacing.hours_available : pacing.hours_needed > 0 ? 2 : 0;
  return { behind: pacing.status === "behind", ratio, over: ratio > 1 };
}
