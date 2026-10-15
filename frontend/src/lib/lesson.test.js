// Lesson loading: delayed "still generating" signal, bounded wait, abort, and no false success after a timeout.
import assert from "node:assert/strict";
import { test } from "node:test";
import { LESSON_TIMEOUT_MS, SLOW_AFTER_MS, loadWithDeadline } from "./lesson.js";

/** Manual timers: fire(ms) runs every timer scheduled at or before ms. */
function clock() {
  const timers = new Map();
  let id = 0;
  return {
    setTimer: (fn, ms) => (timers.set(++id, { fn, ms }), id),
    clearTimer: (t) => timers.delete(t),
    fire: (ms) => [...timers].filter(([, t]) => t.ms <= ms).forEach(([k, t]) => (timers.delete(k), t.fn())),
    pending: () => timers.size,
  };
}
const deferred = () => {
  let resolve, reject;
  const promise = new Promise((a, b) => ((resolve = a), (reject = b)));
  return { promise, resolve, reject };
};

test("the backend's 90s budget fits inside the client timeout", () => {
  assert.ok(LESSON_TIMEOUT_MS > 90000 + 10000 && SLOW_AFTER_MS < 10000);
});

test("a fast lesson resolves, never shows the slow state, and clears both timers", async () => {
  const c = clock();
  let slow = false;
  const { promise } = loadWithDeadline(async () => ({ lesson: 1 }), { ...c, onSlow: () => (slow = true) });
  assert.deepEqual(await promise, { lesson: 1 });
  assert.equal(slow, false);
  assert.equal(c.pending(), 0);
});

test("a slow lesson shows 'still generating' after the delay and still succeeds", async () => {
  const c = clock();
  const reply = deferred();
  let slow = 0;
  const { promise } = loadWithDeadline(() => reply.promise, { ...c, onSlow: () => slow++ });
  await Promise.resolve();
  c.fire(SLOW_AFTER_MS);
  assert.equal(slow, 1);
  reply.resolve({ lesson: "late" });
  assert.deepEqual(await promise, { lesson: "late" });
  assert.equal(c.pending(), 0);
});

test("a hung lesson aborts at the timeout and rejects with a retryable TimeoutError", async () => {
  const c = clock();
  let signal;
  const { promise } = loadWithDeadline(
    (s) => ((signal = s), new Promise((_, rej) => s.addEventListener("abort", () => rej(new DOMException("aborted", "AbortError"))))),
    c
  );
  await Promise.resolve();
  c.fire(LESSON_TIMEOUT_MS);
  await assert.rejects(promise, (e) => e.name === "TimeoutError" && /safe/.test(e.message));
  assert.equal(signal.aborted, true);
});

test("a reply arriving after the timeout is not reported as success", async () => {
  const c = clock();
  const reply = deferred();
  const { promise } = loadWithDeadline(() => reply.promise, c); // send ignores the abort signal
  await Promise.resolve();
  c.fire(LESSON_TIMEOUT_MS);
  reply.resolve({ lesson: "too late" });
  await assert.rejects(promise, (e) => e.name === "TimeoutError");
});

test("server errors pass through unchanged (status kept for the error panel)", async () => {
  const c = clock();
  const err = Object.assign(new Error("item not found"), { status: 404 });
  await assert.rejects(loadWithDeadline(async () => Promise.reject(err), c).promise, (e) => e === err);
  assert.equal(c.pending(), 0);
});

test("cancel aborts the request and clears the timers", async () => {
  const c = clock();
  let signal;
  const { promise, cancel } = loadWithDeadline((s) => ((signal = s), new Promise(() => {})), c);
  await Promise.resolve();
  cancel();
  assert.equal(signal.aborted, true);
  assert.equal(c.pending(), 0);
  void promise;
});
