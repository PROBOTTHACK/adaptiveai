// AI usage dashboard view model (M9a).
import assert from "node:assert/strict";
import { test } from "node:test";
import { daySeries, flagInfo, fmtCount, fmtMs, fmtPct, modelLabel, outcomeText, sortRows, limitRow, resetText, startSteps, tiles, usageState } from "./usage.js";

test("formatting", () => {
  assert.equal(fmtMs(0), "–");
  assert.equal(fmtMs(850), "850 ms");
  assert.equal(fmtMs(23700), "23.7 s");
  assert.equal(fmtCount(999), "999");
  assert.equal(fmtCount(1234), "1.2k");
  assert.equal(fmtCount(32493), "32k");
  assert.equal(fmtCount(undefined), "0");
  assert.equal(fmtPct(0.857), "86%");
  assert.equal(flagInfo("failing").label, "Failing");
  assert.equal(flagInfo("new-flag").label, "new-flag");
});

test("day series fills missing days and ends today", () => {
  const s = daySeries([{ day: "2026-12-09", requests: 5, ok: 4, invalid: 1, failed: 0 }], 3, "2026-12-10");
  assert.deepEqual(
    s.map((d) => [d.day, d.requests, d.ok]),
    [
      ["2026-12-08", 0, 0],
      ["2026-12-09", 5, 4],
      ["2026-12-10", 0, 0],
    ]
  );
});

test("tiles, sorting and outcomes", () => {
  const t = tiles({ requests: 44, ok_rate: 0.4, failed: 26, p95_ms: 40000, tokens_in: 32493, tokens_out: 15697 }, { calls: 21 });
  assert.deepEqual(t.map((x) => x.value), ["44", "40%", "26", "40.0 s", "32k / 16k", "21"]);
  assert.equal(modelLabel({ provider: "groq", model: "openai/gpt-oss-120b" }), "groq / openai/gpt-oss-120b");
  assert.equal(flagInfo("rejected").label, "Rejected");
  const rows = [{ task: "b", calls: 1 }, { task: "a", calls: 5 }];
  assert.deepEqual(sortRows(rows).map((r) => r.task), ["a", "b"]);
  assert.deepEqual(sortRows(rows, "task").map((r) => r.task), ["a", "b"]);
  assert.equal(outcomeText({ ok: 15, invalid: 1, http_5xx: 3 }), "http_5xx 3 · invalid 1 · ok 15");
});

test("usageState picks error, not recording, empty or ready", () => {
  const totals = (requests, calls) => ({ recording: true, requests: { totals: { requests } }, tasks: { totals: { calls } } });
  assert.equal(usageState(null, new Error("x")), "error");
  assert.equal(usageState(null, null), null);
  assert.equal(usageState({ recording: false }, null), "not_recording");
  assert.equal(usageState(totals(0, 0), null), "empty");
  assert.equal(usageState(totals(3, 0), null), "ready");
  assert.equal(usageState(totals(0, 2), null), "ready");
});

test("startSteps puts the API restart first when nothing can be recorded yet", () => {
  assert.equal(startSteps("not_recording")[0].key, "restart");
  assert.equal(startSteps("error")[0].key, "restart");
  assert.deepEqual(startSteps("empty").map((s) => s.key), ["live", "restart", "use"]);
});

test("limitRow shows used / cap, the share and whether the limit is reached", () => {
  assert.deepEqual(limitRow({ cap: 1000, used_today: 312, reached: false }), { value: "312 / 1.0k today", share: 0.312, reached: false, tone: "accent" });
  assert.deepEqual(limitRow({ cap: null, used_today: 4, reached: true }), { value: "4 today", share: null, reached: true, tone: "detour" });
  assert.equal(limitRow({ cap: 2, used_today: 5, reached: true }).share, 1);
});

test("resetText formats the reset time and tolerates bad input", () => {
  assert.match(resetText("2026-12-12T08:00:00Z", "en-GB"), /^resets \d{2}:\d{2}$/);
  assert.equal(resetText("nope"), "");
});
