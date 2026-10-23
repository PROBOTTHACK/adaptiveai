// Goal profile body and the route's plan note (L5 features that the UI merge had dropped or broken).
import assert from "node:assert/strict";
import { test } from "node:test";
import { PROFILE_MAX, goalProfile, planNote } from "./plan.js";

test("goalProfile trims and caps free text and keeps a known level", () => {
  const p = goalProfile({ level: "advanced", background: "  Python  ", aims: "x".repeat(PROFILE_MAX + 50) });
  assert.deepEqual(p, { level: "advanced", background: "Python", aims: "x".repeat(PROFILE_MAX) });
});

test("goalProfile defaults to beginner and empty text", () => {
  assert.deepEqual(goalProfile(), { level: "beginner", background: "", aims: "" });
  assert.equal(goalProfile({ level: "guru" }).level, "beginner");
});

test("planNote shows the AI rationale only for a non-standard plan source", () => {
  const ai = planNote({ plan_source: "gemini", plan_rationale: "Backend first for your API aims." });
  assert.equal(ai.ai, true);
  assert.equal(ai.label, "Personalised by AI");
  assert.equal(ai.text, "Backend first for your API aims.");
  for (const goal of [{ plan_source: "standard", plan_rationale: "ignored" }, {}, null]) {
    const n = planNote(goal);
    assert.equal(n.ai, false);
    assert.equal(n.label, "Standard path");
  }
});

test("planNote falls back to a generic sentence when the AI gave no rationale", () => {
  assert.match(planNote({ plan_source: "openrouter", plan_rationale: "" }).text, /prerequisites/);
});
