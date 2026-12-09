// Remedial branches view model (M8a).
import assert from "node:assert/strict";
import { test } from "node:test";
import { actionCopy, itemKind, pausedText, refresherCopy } from "./branches.js";
import { statusChip } from "./nodes.js";

const A = { id: 1, title: "HTML basics", kind: "prereq" };
const B = { id: 2, title: "Event loop basics", kind: "new" };

test("action copy", () => {
  assert.equal(actionCopy({ action: "branch_prereq", branch: [A], learner_note: "" }).title, "Fix HTML basics first");
  assert.equal(actionCopy({ action: "branch_micro", branch: [A, B], learner_note: "Nearly." }).body, "Nearly.");
  assert.match(actionCopy({ action: "branch_micro", branch: [A, B] }).title, /HTML basics, Event loop basics/);
  assert.equal(actionCopy({ action: "retry" }).tone, "accent");
  assert.match(actionCopy({ action: "retry_with_focus" }).body, /listed again/);
  assert.equal(actionCopy({ action: "advance" }), null);
  assert.equal(actionCopy(null), null);
});

test("paused text, kinds and status chip", () => {
  assert.equal(pausedText([A]), "This topic waits until you finish this refresher: HTML basics.");
  assert.match(pausedText([A, B]), /these 2 refreshers/);
  assert.equal(pausedText([]), "");
  assert.equal(itemKind(B), "New concept");
  assert.equal(itemKind({}), "Refresher");
  assert.equal(statusChip("paused").label, "Paused: refresher first");
});

test("refresher result copy", () => {
  assert.match(refresherCopy({ passed: true, merged: [{ key: "css", title: "CSS" }] }).body, /Back to CSS/);
  assert.match(refresherCopy({ passed: true, merged: [] }).body, /still waiting/);
  assert.equal(refresherCopy({ passed: false }).title, "Not yet");
  assert.equal(refresherCopy(null), null);
});
