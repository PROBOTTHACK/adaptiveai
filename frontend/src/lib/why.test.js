// "Why?" drawer view model (M9a).
import assert from "node:assert/strict";
import { test } from "node:test";
import { entryTone, headline, inputLines, shortDate, sourceBadge } from "./why.js";

test("source badge: AI with its provider, otherwise Rule", () => {
  assert.deepEqual(sourceBadge({ ai: true, source: "groq" }), { label: "AI · Groq", tone: "lilac" });
  assert.equal(sourceBadge({ ai: true, source: "gemini/gemini-2.5-flash" }).label, "AI · Gemini");
  assert.equal(sourceBadge({ ai: true, source: "newco" }).label, "AI · newco");
  assert.deepEqual(sourceBadge({ ai: false, source: "heuristic" }), { label: "Rule", tone: "locked" });
  assert.equal(sourceBadge(undefined).label, "Rule");
});

test("dates, tones, inputs and headline", () => {
  assert.equal(shortDate(null), "");
  assert.equal(shortDate("not a date"), "");
  assert.ok(shortDate("2026-12-09T14:05:00", "en-US").includes("Dec"));
  assert.equal(entryTone({ kind: "test_diagnostic", title: "Diagnostic 5/5 (100%) -> skipped" }), "bg-mastery");
  assert.equal(entryTone({ kind: "test_gate", title: "Topic test 1/5 (20%) -> not passed" }), "bg-ink-faint");
  assert.equal(entryTone({ kind: "branch_prereq" }), "bg-detour");
  assert.equal(entryTone({ kind: "merge" }), "bg-mastery");
  assert.equal(entryTone({ kind: "replan" }), "bg-accent");
  assert.deepEqual(inputLines({ topic: "css", refreshers: ["HTML", "Box model"], weak_subtopics: [], score: 80 }), [
    "Topic: css",
    "Refreshers: HTML, Box model",
  ]);
  assert.equal(headline([{ title: "Back to the topic", rationale: "" }]), "Back to the topic");
  assert.equal(headline([{ title: "t", rationale: "Because." }]), "Because.");
  assert.equal(headline([]), "No decisions yet");
});
