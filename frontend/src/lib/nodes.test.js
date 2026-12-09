// Roadmap topic view model (M6).
import assert from "node:assert/strict";
import { test } from "node:test";
import { answeredCount, checklist, isDone, isOpenable, outcomeCopy, percent, progressLabel, statusChip } from "./nodes.js";

const NODE = {
  status: "open",
  subtopics: [
    { key: "s0", title: "Event loop" },
    { key: "s1", title: "Promises" },
    { key: "s2", title: "async/await" },
  ],
  weak_subtopics: [{ key: "s2", title: "async/await" }],
};

test("status chips and openability", () => {
  assert.equal(statusChip("pending_diagnostic").label, "Ready to start");
  assert.equal(statusChip("skipped").tone, "mastery");
  assert.equal(statusChip(undefined), null);
  assert.equal(isOpenable({ status: "locked" }), false);
  assert.equal(isOpenable({ status: null }), false);
  assert.equal(isOpenable({ status: "open" }), true);
  assert.equal(isDone("passed") && isDone("skipped") && !isDone("open"), true);
});

test("checklist puts weak subtopics first and keeps only them after a partial skip", () => {
  assert.deepEqual(checklist(NODE).map((r) => [r.key, r.weak]), [["s2", true], ["s0", false], ["s1", false]]);
  assert.deepEqual(checklist({ ...NODE, status: "partial" }).map((r) => r.key), ["s2"]);
  assert.deepEqual(checklist(undefined), []);
});

test("outcome copy for every result", () => {
  assert.equal(outcomeCopy({ kind: "diagnostic", outcome: "skipped", unlocked: ["b"] }).body, "It's marked as skipped. A new topic is ready.");
  assert.match(outcomeCopy({ kind: "diagnostic", outcome: "partial", weak_subtopics: [{ title: "Promises" }] }).body, /Promises/);
  assert.equal(outcomeCopy({ kind: "diagnostic", outcome: "open" }).title, "Let's learn this topic");
  assert.equal(outcomeCopy({ kind: "gate", outcome: "passed", unlocked: ["b", "c"] }).body, "Well done. 2 new topics are ready.");
  assert.match(outcomeCopy({ kind: "gate", outcome: "open", weak_subtopics: [{ title: "Forms" }] }).body, /Focus on Forms/);
  assert.match(outcomeCopy({ kind: "gate", outcome: "open" }).body, /^Review the topic/);
});

test("small helpers", () => {
  assert.equal(percent(0.666), "67%");
  assert.equal(percent(undefined), "0%");
  assert.equal(answeredCount([{ id: "a" }, { id: "b" }], { a: 0 }), 1);
  assert.equal(progressLabel({ done: 2, total: 9, complete: false }), "2 of 9 topics done");
  assert.equal(progressLabel({ done: 9, total: 9, complete: true }), "Roadmap complete");
  assert.equal(progressLabel(null), null);
});
