// Roadmap view model (M3).
import assert from "node:assert/strict";
import { test } from "node:test";
import { buildChip, evidenceLabel, goalText, hoursPerWeek, nodeChips, roadmapBody, roadmapSummary, safeUrl, sourceLabel, sourcesLabel, weekRows, weekSpan } from "./roadmap.js";

const node = (key, est_hours, week_start, week_end, extra = {}) => ({ key, title: key, est_hours, week_start, week_end,
  priority: "must_have", kind: "topic", ...extra });
const CUR = {
  source: "template:ai_engineer",
  nodes: [node("a", 6, 1, 1), node("b", 8, 1, 2, { priority: "nice_to_have" }), node("cap", 10, 3, 4, { kind: "project" })],
  weeks: [{ week: 1, starts: ["a", "b"], continues: [] }, { week: 2, starts: [], continues: ["b"] },
    { week: 3, starts: ["cap"], continues: [] }, { week: 4, starts: [], continues: ["cap"] }],
};

test("goalText trims and enforces the length bounds", () => {
  assert.equal(goalText("  AI Engineer in 3 months "), "AI Engineer in 3 months");
  assert.equal(goalText(" ab "), null);
  assert.equal(goalText("x".repeat(301)), null);
  assert.equal(goalText(undefined), null);
});

test("roadmapBody leaves an empty deadline out", () => {
  const profile = { level: "beginner", background: "", aims: "" };
  assert.deepEqual(roadmapBody({ text: " Data analyst ", deadline: "", weekly: "8", profile }),
    { goal_text: "Data analyst", weekly_hours: 8, profile });
  assert.equal(roadmapBody({ text: "Data analyst", deadline: "2027-03-01", weekly: 8, profile }).deadline, "2027-03-01");
});

test("weekRows spreads a node's hours over its weeks", () => {
  const rows = weekRows(CUR);
  assert.deepEqual(rows.map((r) => [r.week, r.starts.map((n) => n.key), r.continues.map((n) => n.key), r.hours]), [
    [1, ["a", "b"], [], 10], [2, [], ["b"], 4], [3, ["cap"], [], 5], [4, [], ["cap"], 5]]);
  assert.equal(hoursPerWeek(node("x", 9, 2, 4)), 3);
  assert.deepEqual(weekRows(null), []);
});

test("chips, spans and labels", () => {
  assert.deepEqual(nodeChips(CUR.nodes[2]).map((c) => c.label), ["Project", "Core"]);
  assert.deepEqual(nodeChips(CUR.nodes[1]).map((c) => c.label), ["Optional"]);
  assert.equal(weekSpan(CUR.nodes[1]), "Weeks 1–2");
  assert.equal(weekSpan(CUR.nodes[0]), "Week 1");
  assert.equal(weekSpan({ week_start: null }), "");
  assert.equal(sourceLabel("template:mern"), "Standard roadmap");
  assert.equal(sourceLabel("gemini"), "Built by AI (gemini)");
  assert.equal(sourceLabel("learned:data_scientist"), "AI roadmap for this role (saved)");
});

test("evidence and sources labels", () => {
  assert.equal(evidenceLabel({ evidence: { mentioned_in: 4, of: 6 } }), "In 4 of 6 sources");
  assert.equal(evidenceLabel({ evidence: { mentioned_in: 1, of: 1 } }), "In 1 of 1 source");
  assert.equal(evidenceLabel({ evidence: null }), null);
  assert.equal(evidenceLabel({}), null);
  const src = [{ url: "https://a.org", title: "A" }, { url: "https://b.org", title: "B" }];
  assert.equal(sourcesLabel({ sources: src, evidence_kind: "web" }), "Based on 2 job descriptions and roadmaps");
  assert.match(sourcesLabel({ sources: src, evidence_kind: "sample" }), /^Sample sources \(2\)/);
  assert.equal(sourcesLabel({ sources: [], evidence_kind: "none" }), null);
  assert.equal(sourcesLabel(undefined), null);
  assert.equal(safeUrl("https://x.org/a"), "https://x.org/a");
  assert.equal(safeUrl("javascript:alert(1)"), null);
  assert.equal(safeUrl(undefined), null);
});

test("buildChip follows the build status", () => {
  assert.equal(buildChip("building").label, "Building…");
  assert.equal(buildChip("failed").label, "Build failed");
  assert.equal(buildChip("ready").label, "Roadmap");
});

test("roadmapSummary counts topics, core topics, hours and weeks", () => {
  assert.deepEqual(roadmapSummary(CUR), { topics: 3, core: 2, hours: 24, weeks: 4 });
  assert.deepEqual(roadmapSummary(undefined), { topics: 0, core: 0, hours: 0, weeks: 0 });
});
