// Roadmap lesson view model (M7).
import assert from "node:assert/strict";
import { test } from "node:test";
import { gateShare, gateText, groundingCopy, lessonRows, nextLessonKey, sourceList, videoHref } from "./lessons.js";

const SYL = {
  lessons: [
    { key: "a", title: "Event loop", day_index: 1, est_minutes: 40, kind: "lesson", subtopic_title: "The event loop", done: true, started: true },
    { key: "b", title: "Practice", day_index: 2, est_minutes: 30, kind: "practice", subtopic_title: null, done: false, started: true },
    { key: "c", title: "Odd", day_index: 3, est_minutes: 20, kind: "weird" },
  ],
};

test("rows carry day, minutes, kind label and progress", () => {
  const rows = lessonRows(SYL);
  assert.deepEqual(rows[0], { key: "a", title: "Event loop", day: 1, minutes: 40, kind: "Lesson", subtopic: "The event loop", done: true, started: true });
  assert.equal(rows[1].kind, "Practice");
  assert.equal(rows[2].kind, "Lesson");
  assert.deepEqual(lessonRows(null), []);
  assert.equal(nextLessonKey(SYL), "b");
  assert.equal(nextLessonKey({ lessons: [{ key: "a", done: true }] }), null);
});

test("gate copy and share", () => {
  assert.equal(gateText({ done: 3, total: 5, gate_at: 4 }), "3 of 5 lessons done: the topic test opens at 4.");
  assert.equal(gateText({ done: 1, total: 1, gate_at: 1 }), "1 of 1 lesson done: the topic test is open.");
  assert.equal(gateText(null), "");
  assert.equal(gateShare({ done: 2, gate_at: 4 }), 0.5);
  assert.equal(gateShare({ done: 9, gate_at: 4 }), 1);
  assert.equal(gateShare(null), 0);
});

test("sources keep only http(s) links and show the host", () => {
  const out = sourceList([
    { title: "MDN", url: "https://www.developer.mozilla.org/x", contributed: "Basics" },
    { title: "bad", url: "javascript:alert(1)" },
    { title: "", url: "http://example.org/a" },
  ]);
  assert.equal(out.length, 2);
  assert.equal(out[0].host, "developer.mozilla.org");
  assert.equal(out[1].title, "example.org");
});

test("grounding notice and video link safety", () => {
  assert.equal(groundingCopy({ grounded: true }).tone, "mastery");
  assert.match(groundingCopy({ grounded: false, served_by: "mock" }).body, /outline/);
  assert.match(groundingCopy({ grounded: false, served_by: "gemini" }).body, /own knowledge/);
  assert.equal(videoHref("https://www.youtube.com/results?search_query=a+b"), "https://www.youtube.com/results?search_query=a+b");
  assert.equal(videoHref("https://evil.example/?search_query=x"), null);
  assert.equal(videoHref(undefined), null);
});
