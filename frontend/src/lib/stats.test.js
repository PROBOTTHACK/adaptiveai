// Dashboard figures: derived only from the path model, never invented.
import assert from "node:assert/strict";
import { test } from "node:test";
import { detours, moduleScores, pace, pathMix, progress, skipped } from "./stats.js";

const item = (id, concept_id, status, branches = []) => ({ id, concept_id, title: `T ${concept_id}`, status, branches });
const branch = { id: 9, depth: 1, status: "active", parentItem: { id: 3, title: "Data Fetching" }, items: [item(7, "js_fetch", "available")] };
const model = {
  targets: ["a", "b", "c", "d", "e"],
  counts: { known: 2, mastered: 1, paused: 1, available: 1 },
  nodes: { a: { skipped: true }, b: { skipped: true }, c: { skipped: false }, d: { skipped: false }, e: { skipped: false } },
  branches: [branch, { ...branch, id: 10, status: "resolved", items: [item(8, "js_async", "passed"), item(11, "js_async", "passed")] }],
  path: {
    items: [item(1, "c", "passed", [{ status: "resolved" }]), item(2, "e", "passed"), item(3, "d", "paused")],
    mastery: { c: { confidence: 1 }, e: { confidence: 2 / 3 } },
  },
};

test("progress counts known + mastered over all targets", () => {
  assert.deepEqual(progress(model), { done: 3, total: 5, ratio: 0.6 });
  assert.equal(progress({ targets: [], counts: {} }).ratio, 1);
});

test("path mix buckets every state once and sums to the target count", () => {
  const mix = pathMix(model);
  assert.deepEqual(
    mix.map((m) => [m.key, m.n]),
    [
      ["known", 2],
      ["mastered", 1],
      ["active", 2],
      ["locked", 0],
    ]
  );
  assert.equal(
    mix.reduce((s, m) => s + m.n, 0),
    model.targets.length
  );
});

test("skipped concepts save one module's hours each", () => {
  assert.deepEqual(skipped(model), { n: 2, hours: 4 });
});

test("module scores use only passed main modules and their recorded confidence", () => {
  const { rows, average } = moduleScores(model);
  assert.deepEqual(
    rows.map((r) => [r.id, r.score, r.afterDetour]),
    [
      [1, 1, true],
      [2, 2 / 3, false],
    ]
  );
  assert.equal(average, (1 + 2 / 3) / 2);
  assert.equal(moduleScores({ path: { items: [], mastery: {} } }).average, null);
});

test("detours list parent, unique gap names and modules left", () => {
  const d = detours(model, (id) => id.toUpperCase());
  assert.deepEqual(d[0], { id: 9, depth: 1, active: true, from: "Data Fetching", gaps: ["JS_FETCH"], left: 1 });
  assert.deepEqual(d[1].gaps, ["JS_ASYNC"]);
  assert.equal(d[1].left, 0);
});

test("pace ratio handles zero available time", () => {
  assert.deepEqual(pace({ hours_needed: 4, hours_available: 8, status: "on_track" }), { behind: false, ratio: 0.5, over: false });
  assert.equal(pace({ hours_needed: 4, hours_available: 0, status: "behind" }).over, true);
  assert.equal(pace({ hours_needed: 0, hours_available: 0, status: "on_track" }).ratio, 0);
});
