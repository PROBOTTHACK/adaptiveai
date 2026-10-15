// Run with `npm test` (Node's built-in runner; no extra dependencies).
import assert from "node:assert/strict";
import { test } from "node:test";
import { classifySubmitError, createSubmitter } from "./submission.js";

const httpError = (status, message) => Object.assign(new Error(message), { status });

/** Manual timer so timeouts are deterministic. */
function fakeTimer() {
  const t = { fire: null, cleared: false };
  t.set = (fn) => ((t.fire = fn), 1);
  t.clear = () => (t.cleared = true);
  return t;
}

test("success resolves graded and clears the timer", async () => {
  const t = fakeTimer();
  const submit = createSubmitter({ setTimer: t.set, clearTimer: t.clear });
  const out = await submit(async () => ({ outcome: "advance" }));
  assert.deepEqual(out, { kind: "graded", result: { outcome: "advance" } });
  assert.equal(t.cleared, true);
});

test("a second call while in flight sends no second request", async () => {
  let calls = 0;
  let release;
  const gate = new Promise((r) => (release = r));
  const submit = createSubmitter({ setTimer: () => 1, clearTimer: () => {} });
  const send = () => {
    calls++;
    return gate;
  };
  const a = submit(send);
  const b = submit(send);
  assert.equal(a, b);
  release({ outcome: "retry" });
  await a;
  assert.equal(calls, 1);
});

test("after a graded result no further request is sent", async () => {
  let calls = 0;
  const submit = createSubmitter({ setTimer: () => 1, clearTimer: () => {} });
  const send = async () => (calls++, { outcome: "merged" });
  await submit(send);
  const again = await submit(send);
  assert.equal(calls, 1);
  assert.equal(again.kind, "graded");
});

test("a hung request times out as uncertain, aborts, and frees the loading state", async () => {
  const t = fakeTimer();
  const submit = createSubmitter({ setTimer: t.set, clearTimer: t.clear });
  let signal;
  const pending = submit((s) => {
    signal = s;
    return new Promise((_, reject) => s.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError"))));
  });
  await new Promise((r) => setImmediate(r)); // let the submitter call send() and register the abort listener
  t.fire();
  const out = await pending;
  assert.deepEqual(out, { kind: "uncertain", reason: "timeout" });
  assert.equal(signal.aborted, true);
  // Not retried automatically; an explicit second call is allowed and sends again.
  let sent = false;
  await submit(async () => ((sent = true), {}));
  assert.equal(sent, true);
});

test("network failure is uncertain, never success", async () => {
  const submit = createSubmitter({ setTimer: () => 1, clearTimer: () => {} });
  const out = await submit(async () => {
    throw new TypeError("Failed to fetch");
  });
  assert.deepEqual(out, { kind: "uncertain", reason: "network" });
});

test("a synchronous throw from send is still classified", async () => {
  const submit = createSubmitter({ setTimer: () => 1, clearTimer: () => {} });
  const out = await submit(() => {
    throw new TypeError("boom");
  });
  assert.equal(out.kind, "uncertain");
});

test("server responses are classified from the backend's answer", () => {
  assert.deepEqual(classifySubmitError(httpError(409, "attempt already submitted")), { kind: "already_graded" });
  assert.equal(classifySubmitError(httpError(409, "attempt 3 is stale; only the newest attempt can be submitted")).kind, "stale");
  assert.equal(classifySubmitError(httpError(422, "bad body")).kind, "rejected");
  assert.deepEqual(classifySubmitError(httpError(500, "Internal Server Error")), { kind: "uncertain", reason: "server" });
});
