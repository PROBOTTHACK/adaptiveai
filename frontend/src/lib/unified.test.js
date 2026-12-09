// M8c: one view model for MERN tracks and AI-built roadmaps (the graph comes with the path response).
import assert from "node:assert/strict";
import { test } from "node:test";
import { goalCertificate, makeGraph, modelOf, ownGraph, resumeReason } from "./model.js";
import { progress } from "./stats.js";

const buildModel = (path) => modelOf(path, ownGraph(path), path.graph.targets);

const concepts = [
  { id: "sql_basics", name: "SQL basics", prereqs: [], priority: "must_have" },
  { id: "sql_analytics", name: "SQL analytics", prereqs: ["sql_basics"], priority: "must_have" },
  { id: "storytelling", name: "Storytelling", prereqs: ["sql_analytics"], priority: "nice_to_have" },
];
const item = (id, concept, status, extra = {}) => ({
  id, concept_id: concept, title: concept, position: 0, kind: "main", status, depth: 0, branches: [], ...extra,
});

function roadmapPath({ cert = false } = {}) {
  const refresher = item("rem7", "sql_basics", "available", { kind: "branch", depth: 1, remedial_id: 7 });
  return {
    goal: { id: 3, kind: "roadmap", cluster_id: "template:x", cluster_name: "Data Analyst", diagnostic_done: false, status: "active" },
    goal_certificate: "roadmap:data_analyst",
    pacing: { remaining_items: 2, hours_needed: 30, hours_available: 60, weeks_left: 5, status: "on_track", progress_pct: 33 },
    items: [
      item(11, "sql_basics", "passed", { skipped: true }),
      item(12, "sql_analytics", "paused", { branches: [{ id: "r12", depth: 1, status: "active", items: [refresher] }] }),
      item(13, "storytelling", "locked"),
    ],
    active_branches: [{ branch_id: "r12", parent_item_id: 12, parent_title: "SQL analytics", gap_concepts: ["SQL basics"] }],
    certificates: cert ? [{ cluster_id: "roadmap:data_analyst", public_id: "abc", cluster_name: "Data Analyst" }] : [],
    mastery: { sql_basics: { confidence: 0.9, mastered: true } },
    graph: { concepts, targets: concepts.map((c) => c.id) },
  };
}

test("a roadmap model uses its own graph, states and detours", () => {
  const m = buildModel(roadmapPath());
  assert.equal(m.kind, "roadmap");
  assert.deepEqual(m.targets, ["sql_basics", "sql_analytics", "storytelling"]);
  assert.equal(m.graph.name("sql_analytics"), "SQL analytics");
  // Tested out earlier, now under an active refresher: the map shows the detour, as in MERN.
  assert.ok(m.nodes.sql_basics.skipped && m.nodes.sql_basics.gap.branch.id === "r12");
  assert.equal(m.nodes.sql_analytics.state, "paused");
  assert.equal(m.edges.find((e) => e.to === "sql_analytics").kind, "remediation");
  assert.equal(m.resume.id, "rem7");
  assert.match(resumeReason(m, m.resume), /Closing a gap for “sql_analytics”/);
  assert.deepEqual(progress(m), { done: 0, total: 3, ratio: 0 });
  const after = buildModel({ ...roadmapPath(), items: roadmapPath().items.map((i) => ({ ...i, branches: [] })) });
  assert.equal(after.nodes.sql_basics.state, "known");
  assert.deepEqual(progress(after), { done: 1, total: 3, ratio: 1 / 3 });
});

test("roadmap certificates match by role, tracks by cluster", () => {
  assert.equal(goalCertificate(roadmapPath()), null);
  assert.equal(goalCertificate(roadmapPath({ cert: true })).public_id, "abc");
  const track = { goal: { cluster_id: "react" }, certificates: [{ cluster_id: "react", public_id: "t" }] };
  assert.equal(goalCertificate(track).public_id, "t");
});

test("graph objects: order, levels, unlocks, unknown ids; no graph block -> null", () => {
  const g = makeGraph(concepts);
  assert.deepEqual(g.topoOrder(["storytelling", "sql_basics", "sql_analytics"]), ["sql_basics", "sql_analytics", "storytelling"]);
  assert.deepEqual(g.levels(g.order), [["sql_basics"], ["sql_analytics"], ["storytelling"]]);
  assert.deepEqual(g.unlocks("sql_basics", g.order), ["sql_analytics"]);
  assert.deepEqual([...g.ancestors("storytelling", g.order)].sort(), ["sql_analytics", "sql_basics"]);
  assert.equal(g.name("unknown_key"), "unknown_key");
  assert.equal(ownGraph({ goal: {} }), null); // lib/graph.js then falls back to the MERN catalog
  assert.equal(ownGraph(roadmapPath()).group("storytelling"), "Optional");
});
