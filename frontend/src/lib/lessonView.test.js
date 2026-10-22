// Lesson view model: intro/sections/takeaways keep every part of the server's lesson, in order.
import assert from "node:assert/strict";
import { test } from "node:test";
import { lessonOutline, readMinutes } from "./lessonView.js";

const lesson = (summary) => ({
  title: "Fetch API",
  summary,
  key_points: ["a", "b", "c"],
  snippets: [
    { language: "js", title: "GET", code: "fetch(u)", explanation: "Reads." },
    { language: "js", title: "POST", code: "fetch(u, o)", explanation: "Writes." },
  ],
  practice: { title: "Practice", description: "Try it.", steps: ["one", "two"] },
});

test("multi-paragraph summary: first paragraph is the intro, the rest an Overview section", () => {
  const o = lessonOutline(lesson("Intro para.\n\nSecond para.\n\nThird para."));
  assert.equal(o.intro, "Intro para.");
  assert.deepEqual(o.sections[0], { id: "overview", title: "Overview", paragraphs: ["Second para.", "Third para."] });
});

test("single-paragraph summary: first sentence is the intro, the remainder is kept", () => {
  const o = lessonOutline(lesson("First sentence. Second one! Third?"));
  assert.equal(o.intro, "First sentence.");
  assert.deepEqual(o.sections[0].paragraphs, ["Second one! Third?"]);
});

test("a one-sentence summary has no Overview section", () => {
  const o = lessonOutline(lesson("Only this."));
  assert.equal(o.intro, "Only this.");
  assert.equal(o.sections[0].id, "example-1");
});

test("snippets become numbered code sections, then practice; key points become takeaways", () => {
  const o = lessonOutline(lesson("A. B."));
  assert.deepEqual(
    o.sections.map((s) => s.id),
    ["overview", "example-1", "example-2", "practice"]
  );
  assert.deepEqual(o.sections[1].code, { language: "js", code: "fetch(u)" });
  assert.deepEqual(o.sections[3].steps, ["one", "two"]);
  assert.deepEqual(o.takeaways, ["a", "b", "c"]);
});

test("reading time counts all prose at 200 words a minute, at least one minute", () => {
  assert.equal(readMinutes(lesson("short")), 1);
  assert.equal(readMinutes(lesson(Array(450).fill("w").join(" "))), 3);
});
