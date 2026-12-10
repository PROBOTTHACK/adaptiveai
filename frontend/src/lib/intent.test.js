// node --test: intent box helpers (M9b).
import assert from "node:assert/strict";
import { test } from "node:test";
import { DEFAULT_EXAMPLES, MAX_TEXT, afterConfirm, canAsk, confirmAction, examplesFor, understoodBy } from "./intent.js";

test("canAsk refuses blank and too-long text", () => {
  assert.equal(canAsk("redo my plan"), true);
  assert.equal(canAsk("   "), false);
  assert.equal(canAsk(undefined), false);
  assert.equal(canAsk("x".repeat(MAX_TEXT + 1)), false);
});

test("confirmAction names every action and falls back", () => {
  assert.equal(confirmAction("test_out").label, "Take the test-out");
  assert.equal(confirmAction("set_weekly_hours").icon, "Clock");
  assert.deepEqual(confirmAction("whatever"), { label: "Do it", icon: "Check" });
});

test("afterConfirm maps the server's answer to what the screen does", () => {
  assert.deepEqual(afterConfirm({ action: "open", navigate: 7 }), { kind: "navigate", nodeId: 7 });
  assert.deepEqual(afterConfirm({ action: "explain", why: { node_id: null } }), { kind: "why", nodeId: null });
  assert.deepEqual(afterConfirm({ action: "replan", replan: null, message: "fits" }), { kind: "replan", message: "fits" });
  assert.equal(afterConfirm({ action: "set_weekly_hours", hours: 5, message: "m" }).kind, "hours");
  assert.equal(afterConfirm(null).kind, "none");
});

test("understoodBy says who understood the request", () => {
  assert.equal(understoodBy("heuristic"), "Matched by keywords");
  assert.equal(understoodBy("groq"), "Understood by groq");
});

test("examplesFor prefers the roadmap's own examples", () => {
  assert.deepEqual(examplesFor(["I already know SQL", "a", "b", "c", "d"]), ["I already know SQL", "a", "b", "c"]);
  assert.deepEqual(examplesFor([], ["x"]), ["x"]);
  assert.equal(examplesFor(undefined), DEFAULT_EXAMPLES);
});
