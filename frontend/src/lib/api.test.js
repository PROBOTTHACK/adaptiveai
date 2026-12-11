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
globalThis.window = { location: { origin: "http://localhost:5173" } };
const { api, busyRetry, session, verifyUrl } = await import("../api.js");

beforeEach(() => {
  calls = [];
  session.set({ user_id: 7, name: "ada" });
});

test("submitTest POSTs attempt_id + answers to the item's submit endpoint with the session cookie and signal", async () => {
  reply = json(200, { outcome: "advance" });
  const signal = new AbortController().signal;
  const out = await api.submitTest(12, 34, { q1: 2, q2: 0 }, { signal });
  assert.deepEqual(out, { outcome: "advance" });
  assert.equal(calls.length, 1);
  const { url, init } = calls[0];
  assert.equal(url, "/api/items/12/test/submit");
  assert.equal(init.method, "POST");
  assert.equal(init.headers["X-User-Id"], undefined); // the server reads the HttpOnly session cookie
  assert.equal(init.credentials, "same-origin");
  assert.equal(init.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(init.body), { attempt_id: 34, answers: { q1: 2, q2: 0 } });
  assert.equal(init.signal, signal);
});

test("createGoal sends the learner profile with the goal (empty profile by default)", async () => {
  reply = json(200, { goal: {} });
  const profile = { level: "intermediate", background: "Python", aims: "a todo app" };
  await api.createGoal("mern", "2026-12-01", 5, profile);
  await api.createGoal("react", "2026-12-01", 3);
  assert.equal(calls[0].url, "/api/goals");
  assert.deepEqual(JSON.parse(calls[0].init.body), { cluster_id: "mern", deadline: "2026-12-01", weekly_hours: 5, profile });
  assert.deepEqual(JSON.parse(calls[1].init.body).profile, {});
});

test("409 from the server rejects with status and the backend's detail", async () => {
  reply = json(409, { detail: "attempt already submitted" });
  await assert.rejects(api.submitTest(1, 2, {}), (e) => e.status === 409 && e.message === "attempt already submitted");
});

test("module passes the abort signal so a timed-out lesson request is really cancelled", async () => {
  reply = json(200, { lesson: {} });
  const signal = new AbortController().signal;
  await api.module(5, { signal });
  assert.equal(calls[0].url, "/api/items/5/module");
  assert.equal(calls[0].init.signal, signal);
});

test("verifyUrl: absolute server link when PUBLIC_BASE_URL is set, else this app's origin", () => {
  assert.equal(verifyUrl({ public_id: "p1", verify_url: "https://learn.example.org/verify/p1" }), "https://learn.example.org/verify/p1");
  assert.equal(verifyUrl({ public_id: "p1", verify_url: "/verify/p1" }), "http://localhost:5173/verify/p1");
  assert.equal(verifyUrl({ public_id: "p 1" }), "http://localhost:5173/verify/p%201");
  assert.equal(verifyUrl({ public_id: "p1", verify_url: "javascript:alert(1)" }), "http://localhost:5173/verify/p1");
});

test("5xx without a JSON body still rejects with its status", async () => {
  reply = () => ({ ok: false, status: 502, statusText: "Bad Gateway", json: async () => { throw new SyntaxError("not json"); } });
  await assert.rejects(api.submitTest(1, 2, {}), (e) => e.status === 502);
});

test("api has no duplicate keys (a later key would silently replace an earlier call)", async () => {
  const { readFile } = await import("node:fs/promises");
  const src = await readFile(new URL("../api.js", import.meta.url), "utf8");
  const body = src.slice(src.indexOf("export const api = {"));
  const keys = [...body.matchAll(/^ {2}(\w+):/gm)].map((m) => m[1]);
  assert.deepEqual(keys.filter((k, i) => keys.indexOf(k) !== i), []);
  assert.ok(keys.includes("startNodeTest") && keys.includes("startTest"));
});

test("a GET answered 503 (database busy) is retried; a POST is not", async () => {
  busyRetry.waitMs = 0;
  const replies = [json(503, { detail: "busy" }), json(200, { status: "ready" })];
  reply = () => replies.shift()();
  assert.deepEqual(await api.nodeLesson(3, "intro"), { status: "ready" });
  assert.equal(calls.length, 2);
  calls = [];
  reply = json(503, { detail: "busy" });
  await assert.rejects(api.nodeLesson(3, "intro"), (e) => e.status === 503);
  assert.equal(calls.length, 1 + busyRetry.tries);
  calls = [];
  await assert.rejects(api.submitTest(1, 2, {}), (e) => e.status === 503);
  assert.equal(calls.length, 1);
});
test("register / signIn / signOut use the auth endpoints and never send a token", async () => {
  reply = json(200, { user_id: 1, name: "Ada", email: "ada@example.com", is_admin: false });
  await api.register("ada@example.com", "pw-12345678", "Ada");
  await api.signIn("ada@example.com", "pw-12345678");
  await api.signOut();
  assert.deepEqual(calls.map((c) => [c.url, c.init.method]), [["/api/auth/register", "POST"], ["/api/auth/login", "POST"], ["/api/auth/logout", "POST"]]);
  assert.deepEqual(JSON.parse(calls[0].init.body), { email: "ada@example.com", password: "pw-12345678", name: "Ada" });
  assert.ok(calls.every((c) => !c.init.headers.Authorization));
});
