// Concept graphs and view models derived from GET /goals/{id}/path. Every path carries its goal's own `graph`
// (M8c: AI-built roadmaps and MERN tracks alike); the build-time MERN file is the fallback for older responses and the
// track-only screens. Display only: the backend grades and decides every state change; nothing here is sent back.
import raw from "../../../backend/app/data/webdev_graph.json";
import { makeGraph, modelOf, ownGraph } from "./model.js";

export { ACTIONABLE, actionInBranch, flatten, goalCertificate, isDone, journey, lineage, makeGraph, resumeReason } from "./model.js";

export const CONCEPTS = Object.fromEntries(raw.concepts.map((c) => [c.id, c]));
export const CLUSTERS = Object.fromEntries(raw.clusters.map((c) => [c.id, c]));
export const ALL_CONCEPTS = raw.concepts.map((c) => c.id);

export const conceptName = (id) => CONCEPTS[id]?.name ?? id;
export const prereqs = (id) => CONCEPTS[id]?.prereqs ?? [];
export const clusterName = (id) => CLUSTERS[CONCEPTS[id]?.cluster]?.name ?? "";
export const unlocks = (id, within) => within.filter((c) => prereqs(c).includes(id));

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

/** The MERN catalog as a graph object (track goals, and the fallback when a response has no `graph`). */
export const STATIC_GRAPH = makeGraph(
  raw.concepts.map((c) => ({ id: c.id, name: c.name, prereqs: c.prereqs, group: CLUSTERS[c.cluster]?.name ?? "" }))
);

/** Graph object of a path response: its own `graph` block, else the MERN catalog. */
export function graphOf(path) {
  return ownGraph(path) ?? STATIC_GRAPH;
}

export function buildModel(path) {
  const targets = path.graph?.targets?.length ? path.graph.targets : targetConcepts(path.goal.cluster_id);
  return modelOf(path, graphOf(path), targets);
}
