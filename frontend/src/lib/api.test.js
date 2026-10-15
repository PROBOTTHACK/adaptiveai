// api.submitTest sends the documented request and surfaces server errors with their status.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

const store = new Map();
globalThis.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) };
let calls;
let reply;
globalThis.fetch = async (url, init) => {
  calls.push({ url, init });
  return reply();
};
const json = (status, body) => () => ({ ok: status < 400, status, statusText: `HTTP ${status}`, json: async () => body });
const { api, session } = await import("../api.js");

beforeEach(() => {
  calls = [];
  session.set({ user_id: 7, name: "ada" });
});

test("submitTest POSTs attempt_id + answers to the item's submit endpoint with the user header and signal", async () => {
  reply = json(200, { outcome: "advance" });
  const signal = new AbortController().signal;
  const out = await api.submitTest(12, 34, { q1: 2, q2: 0 }, { signal });
  assert.deepEqual(out, { outcome: "advance" });
  assert.equal(calls.length, 1);
  const { url, init } = calls[0];
  assert.equal(url, "/api/items/12/test/submit");
  assert.equal(init.method, "POST");
  assert.equal(init.headers["X-User-Id"], "7");
  assert.equal(init.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(init.body), { attempt_id: 34, answers: { q1: 2, q2: 0 } });
  assert.equal(init.signal, signal);
});

test("409 from the server rejects with status and the backend's detail", async () => {
  reply = json(409, { detail: "attempt already submitted" });
  await assert.rejects(api.submitTest(1, 2, {}), (e) => e.status === 409 && e.message === "attempt already submitted");
});

test("5xx without a JSON body still rejects with its status", async () => {
  reply = () => ({ ok: false, status: 502, statusText: "Bad Gateway", json: async () => { throw new SyntaxError("not json"); } });
  await assert.rejects(api.submitTest(1, 2, {}), (e) => e.status === 502);
});
