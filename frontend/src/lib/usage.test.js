// AI usage dashboard view model (M9a).
import assert from "node:assert/strict";
import { test } from "node:test";
import { daySeries, flagInfo, fmtCount, fmtMs, fmtPct, outcomeText, sortRows, tiles } from "./usage.js";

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
  const s = daySeries([{ day: "2026-12-09", calls: 5, ok: 4, fallback: 1, failed: 0 }], 3, "2026-12-10");
  assert.deepEqual(
    s.map((d) => [d.day, d.calls, d.ok]),
    [
      ["2026-12-08", 0, 0],
      ["2026-12-09", 5, 4],
      ["2026-12-10", 0, 0],
    ]
  );
});

test("tiles, sorting and outcomes", () => {
  const t = tiles({ calls: 21, ok_rate: 0.9, fallback: 1, p95_ms: 40000, tokens_in: 32493, tokens_out: 15697 });
  assert.deepEqual(t.map((x) => x.value), ["21", "90%", "1", "40.0 s", "32k / 16k"]);
  const rows = [{ task: "b", calls: 1 }, { task: "a", calls: 5 }];
  assert.deepEqual(sortRows(rows).map((r) => r.task), ["a", "b"]);
  assert.deepEqual(sortRows(rows, "task").map((r) => r.task), ["a", "b"]);
  assert.equal(outcomeText({ ok: 15, invalid: 1, http_5xx: 3 }), "http_5xx 3 · invalid 1 · ok 15");
});
