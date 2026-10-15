import assert from "node:assert/strict";
import { test } from "node:test";
import { nextView } from "./view.js";

test("submitting an assessment switches to the result view (regression: spread view.name used to win)", () => {
  const assessment = { name: "assessment", goalId: 1, itemId: 2, attempt: { attempt_id: 3 }, meta: {} };
  const result = { outcome: "advance" };
  const v = nextView("result", { ...assessment, result });
  assert.equal(v.name, "result");
  assert.equal(v.result, result);
  assert.equal(v.attempt.attempt_id, 3);
  assert.equal(v.goalId, 1);
});

test("plain navigation keeps the given fields", () => {
  assert.deepEqual(nextView("dashboard", { goalId: 5 }), { goalId: 5, name: "dashboard" });
  assert.deepEqual(nextView("goals"), { name: "goals" });
});
