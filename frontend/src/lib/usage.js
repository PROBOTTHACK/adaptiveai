// AI usage dashboard view model (M9a): formatting, flag labels and the calls-per-day series from GET /usage.

/** Status colours for a call's result (validated with the dataviz palette checks: CVD-safe on white). */
export const RESULT = [
  { key: "ok", label: "Answered", color: "#0e8a63" },
  { key: "invalid", label: "Invalid answer", color: "#e0a019" },
  { key: "failed", label: "Failed (HTTP error / timeout)", color: "#c2334f" },
];

const FLAG = {
  failing: { label: "Failing", tone: "detour", hint: "30% or more of the calls did not succeed" },
  slow: { label: "Slow", tone: "butter", hint: "p95 latency is over the task's time budget" },
  "fallback-heavy": { label: "Mostly fallback", tone: "lilac", hint: "half or more of the calls fell back" },
  rejected: { label: "Rejected", tone: "detour", hint: "only 4xx answers: bad key, no free access or unknown model" },
  cap_reached: { label: "Daily limit reached", tone: "detour", hint: "skipped until its free quota resets" },
};

export const flagInfo = (flag) => FLAG[flag] ?? { label: flag, tone: "outline", hint: "" };

/** 850 -> "850 ms", 23700 -> "23.7 s", 0/undefined -> "–". */
export function fmtMs(ms) {
  if (!ms) return "–";
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

/** 12345 -> "12.3k", 999 -> "999". */
export function fmtCount(n) {
  if (!n) return "0";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 10_000) return `${Math.round(n / 1000)}k`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}

export const fmtPct = (rate) => `${Math.round((rate || 0) * 100)}%`;

/** One entry per day of the window (oldest first, missing days = 0), ending at `today` (YYYY-MM-DD, UTC). */
export function daySeries(byDay = [], days = 7, today = new Date().toISOString().slice(0, 10)) {
  const got = Object.fromEntries(byDay.map((d) => [d.day, d]));
  const end = new Date(`${today}T00:00:00Z`);
  const out = [];
  for (let i = days - 1; i >= 0; i--) {
    const key = new Date(end.getTime() - i * 86_400_000).toISOString().slice(0, 10);
    const d = got[key] ?? {};
    out.push({ day: key, ok: d.ok ?? 0, invalid: d.invalid ?? 0, failed: d.failed ?? 0, requests: d.requests ?? 0 });
  }
  return out;
}

/** Headline tiles: provider requests (all models together) + agent calls (tasks). */
export function tiles(requests = {}, tasks = {}) {
  return [
    { label: "Model requests", value: fmtCount(requests.requests) },
    { label: "Answered", value: fmtPct(requests.ok_rate) },
    { label: "Failed", value: fmtCount(requests.failed) },
    { label: "p95 latency", value: fmtMs(requests.p95_ms) },
    { label: "Tokens in / out", value: `${fmtCount(requests.tokens_in)} / ${fmtCount(requests.tokens_out)}` },
    { label: "Agent tasks", value: fmtCount(tasks.calls) },
  ];
}

/** "groq/openai/gpt-oss-120b" style label for a model row. */
export const modelLabel = (m) => [m.provider, m.model].filter(Boolean).join(" / ");

/** Sort the per-task table: `key` desc for numbers, asc for text. */
export function sortRows(rows = [], key = "calls") {
  const text = typeof rows[0]?.[key] === "string";
  return [...rows].sort((a, b) => (text ? String(a[key]).localeCompare(String(b[key])) : (b[key] ?? 0) - (a[key] ?? 0)));
}

/** "http_5xx 3 · ok 1" for a provider slot's outcomes, worst first. */
export function outcomeText(outcomes = {}) {
  return Object.entries(outcomes)
    .sort((a, b) => (a[0] === "ok") - (b[0] === "ok") || b[1] - a[1])
    .map(([k, v]) => `${k} ${v}`)
    .join(" · ");
}

/** Which screen the usage page shows: "error" | "not_recording" | "empty" | "ready" (null while loading). */
export function usageState(data, error) {
  if (error) return "error";
  if (!data) return null;
  if (data.recording === false) return "not_recording";
  const none = !data.requests?.totals?.requests && !data.tasks?.totals?.calls;
  return none ? "empty" : "ready";
}

/** The "how to start recording" steps for the empty template; the restart comes first when the table is missing. */
export function startSteps(state) {
  const live = { key: "live", title: "Use live mode", text: "Set LLM_MODE=live in .env. Mock mode never calls a model, so nothing is recorded." };
  const restart = { key: "restart", title: "Restart the API", text: "It updates the database on start, then records every model request." };
  const use = { key: "use", title: "Use the app", text: "Build a roadmap, open a lesson or a topic test: each request shows up here." };
  return state === "not_recording" || state === "error" ? [restart, live, use] : [live, restart, use];
}

/** "resets 13:30" in the viewer's local time, from an ISO time (UTC, "Z"). */
export function resetText(iso, locale) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `resets ${d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })}`;
}

/** One model's daily limit row: {value, share (0-1, null without a cap), reached, tone}. */
export function limitRow(limit) {
  const used = limit.used_today || 0;
  const share = limit.cap ? Math.min(1, used / limit.cap) : null;
  const value = limit.cap ? `${fmtCount(used)} / ${fmtCount(limit.cap)} today` : `${fmtCount(used)} today`;
  return { value, share, reached: Boolean(limit.reached), tone: limit.reached ? "detour" : "accent" };
}
