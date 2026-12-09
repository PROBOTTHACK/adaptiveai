// Background job polling (M4) with fake timers and a fake clock.
import assert from "node:assert/strict";
import { test } from "node:test";
import { JobFailedError, JobTimeoutError, jobRatio, pollJob, stageList } from "./jobs.js";

/** Manual timers: run() fires the pending callback. */
function fakeTimers() {
  const pending = [];
  return {
    setTimer: (fn, ms) => (pending.push({ fn, ms }), pending.length),
    clearTimer: (id) => (pending[id - 1].cleared = true),
    async run() {
      const t = pending.find((p) => !p.done && !p.cleared);
      t.done = true;
      await t.fn();
    },
    get waiting() {
      return pending.filter((p) => !p.done && !p.cleared).map((p) => p.ms);
    },
  };
}

const job = (status, done = 0, extra = {}) => ({ id: 1, status, progress: { stage: "x", done, of: 4 }, ...extra });
const settle = () => new Promise((r) => setImmediate(r));

test("polls every interval, reports progress, resolves when done", async () => {
  const answers = [job("queued"), job("running", 2), job("done", 4)];
  const timers = fakeTimers();
  const seen = [];
  const { promise } = pollJob(async () => answers.shift(), { ...timers, intervalMs: 2000, onProgress: (j) => seen.push(j.status) });
  await settle();
  assert.deepEqual(timers.waiting, [2000]);
  await timers.run();
  await timers.run();
  assert.equal((await promise).status, "done");
  assert.deepEqual(seen, ["queued", "running", "done"]);
  assert.deepEqual(timers.waiting, []);
});

test("a failed job rejects with its learner-safe error", async () => {
  const { promise } = pollJob(async () => job("failed", 1, { error: "Try one of: AI Engineer" }), fakeTimers());
  await assert.rejects(promise, (e) => e instanceof JobFailedError && e.message === "Try one of: AI Engineer");
});

test("times out on the clock and stops polling", async () => {
  let t = 0;
  const timers = fakeTimers();
  const { promise } = pollJob(async () => job("running", 1), { ...timers, timeoutMs: 5000, now: () => t });
  await settle();
  t = 6000;
  await timers.run();
  await assert.rejects(promise, JobTimeoutError);
  assert.deepEqual(timers.waiting, []);
});

test("cancel stops polling quietly; fetch errors reject", async () => {
  const timers = fakeTimers();
  let calls = 0;
  const { cancel } = pollJob(async () => (calls++, job("running", 1)), timers);
  await settle();
  cancel();
  assert.deepEqual(timers.waiting, []);
  assert.equal(calls, 1);
  const boom = pollJob(async () => {
    throw new Error("offline");
  }, fakeTimers());
  await assert.rejects(boom.promise, /offline/);
});

test("stageList and jobRatio follow progress", () => {
  assert.deepEqual(stageList(job("queued")).map((s) => s.state), ["pending", "pending", "pending", "pending", "pending"]);
  assert.deepEqual(stageList(job("running", 2)).map((s) => s.state), ["done", "active", "pending", "pending", "pending"]);
  assert.deepEqual(stageList(job("done", 5)).map((s) => s.state), ["done", "done", "done", "done", "done"]);
  assert.equal(stageList(job("running", 2))[1].key, "researching");
  assert.equal(jobRatio(job("queued")), 0);
  assert.equal(jobRatio(job("running", 2)), 0.375);
  assert.equal(jobRatio(job("done", 4)), 1);
  assert.equal(jobRatio(undefined), 0);
});
