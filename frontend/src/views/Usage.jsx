// AI usage (M9a): how many AI calls the app made for this learner's goals, how many failed or fell back, how slow they
// were and how many tokens they used. Read-only, from GET /usage (agent_runs + the LLM trace).
import { useMemo, useState } from "react";
import { api } from "../api.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { RESULT, daySeries, flagInfo, fmtCount, fmtMs, fmtPct, outcomeText, sortRows, tiles } from "../lib/usage.js";
import * as I from "../ui/icons.jsx";
import { Card, Chip, ErrorState, Heading, Kicker, SelectField, Skeleton, ToggleGroup, cx } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";

const goalLabel = (g) => g.goal_text || g.cluster_name || `Goal ${g.id}`;

function Legend() {
  return (
    <ul className="m-0 flex list-none flex-wrap gap-4 p-0 text-sm text-ink-soft" aria-label="Legend">
      {RESULT.map((r) => (
        <li key={r.key} className="flex items-center gap-2">
          <span aria-hidden="true" className="inline-block size-3 rounded-[3px]" style={{ background: r.color }} />
          {r.label}
        </li>
      ))}
    </ul>
  );
}

/** Calls per day, stacked by result. Hover (or focus) a day for its numbers; "Table" shows the same data as rows. */
function CallsChart({ series }) {
  const [hover, setHover] = useState(null);
  const [asTable, setAsTable] = useState(false);
  const max = Math.max(1, ...series.map((d) => d.calls));
  const showLabels = series.length <= 10;
  return (
    <Card className="flex flex-col gap-4" aria-label="AI calls per day">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Heading as="h2" size="xs">
          Calls per day
        </Heading>
        <button type="button" onClick={() => setAsTable((v) => !v)} className="cursor-pointer text-sm font-bold text-ink-faint underline-offset-2 hover:underline">
          {asTable ? "Show chart" : "Show as table"}
        </button>
      </div>
      {asTable ? (
        <table className="w-full text-left text-sm tabular-nums">
          <thead className="text-ink-faint">
            <tr>
              <th className="py-1.5 font-bold">Day</th>
              {RESULT.map((r) => (
                <th key={r.key} className="py-1.5 text-right font-bold">
                  {r.label}
                </th>
              ))}
              <th className="py-1.5 text-right font-bold">Total</th>
            </tr>
          </thead>
          <tbody>
            {series.map((d) => (
              <tr key={d.day} className="border-t border-canvas-deep">
                <td className="py-1.5">{d.day}</td>
                {RESULT.map((r) => (
                  <td key={r.key} className="py-1.5 text-right">
                    {d[r.key]}
                  </td>
                ))}
                <td className="py-1.5 text-right font-bold">{d.calls}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <>
          <Legend />
          <div className="relative">
            <div className="flex h-[180px] items-end gap-[2px] border-b border-line" role="list">
              {series.map((d, i) => (
                <div
                  key={d.day}
                  role="listitem"
                  tabIndex={0}
                  aria-label={`${d.day}: ${d.calls} calls, ${d.ok} succeeded, ${d.fallback} fell back, ${d.failed} failed`}
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(null)}
                  onFocus={() => setHover(i)}
                  onBlur={() => setHover(null)}
                  className={cx("flex h-full flex-1 cursor-default flex-col justify-end rounded-t-[4px] outline-none", hover === i && "bg-canvas")}
                >
                  <div className="mx-auto flex w-[min(28px,70%)] flex-col-reverse gap-[2px]">
                    {RESULT.map((r) =>
                      d[r.key] > 0 ? (
                        <div
                          key={r.key}
                          className="w-full first:rounded-b-none last:rounded-t-[4px]"
                          style={{ height: `${(d[r.key] / max) * 168}px`, background: r.color }}
                        />
                      ) : null
                    )}
                  </div>
                </div>
              ))}
            </div>
            {hover !== null && (
              <div
                role="tooltip"
                className="pointer-events-none absolute top-0 z-10 rounded-tile bg-ink px-3 py-2 text-sm text-white shadow-lift"
                style={{ left: `${((hover + 0.5) / series.length) * 100}%`, transform: "translateX(-50%)" }}
              >
                <p className="m-0 font-bold">{series[hover].day}</p>
                <p className="m-0 tabular-nums">{series[hover].calls} calls</p>
                {RESULT.map((r) => (
                  <p key={r.key} className="m-0 flex items-center gap-1.5 tabular-nums">
                    <span aria-hidden="true" className="inline-block size-2 rounded-full" style={{ background: r.color }} />
                    {r.label}: {series[hover][r.key]}
                  </p>
                ))}
              </div>
            )}
          </div>
          {showLabels && (
            <div className="flex gap-[2px] text-xs text-ink-faint">
              {series.map((d) => (
                <span key={d.day} className="flex-1 text-center">
                  {d.day.slice(5)}
                </span>
              ))}
            </div>
          )}
        </>
      )}
    </Card>
  );
}

const COLUMNS = [
  ["task", "Task"],
  ["provider", "Provider"],
  ["calls", "Calls"],
  ["ok_rate", "OK"],
  ["fallback", "Fallbacks"],
  ["p50_ms", "p50"],
  ["p95_ms", "p95"],
  ["tokens_in", "Tokens in"],
  ["tokens_out", "Tokens out"],
];

function TaskTable({ rows }) {
  const [key, setKey] = useState("calls");
  const sorted = useMemo(() => sortRows(rows, key), [rows, key]);
  const cell = (r, k) =>
    k === "ok_rate" ? fmtPct(r.ok_rate) : k.endsWith("_ms") ? fmtMs(r[k]) : k.startsWith("tokens") ? fmtCount(r[k]) : k === "provider" ? [r.provider, r.model].filter(Boolean).join(" / ") : r[k];
  return (
    <Card className="flex flex-col gap-3 overflow-x-auto">
      <Heading as="h2" size="xs">
        By task and provider
      </Heading>
      {rows.length === 0 ? (
        <p className="m-0 text-ink-muted">No AI calls in this period.</p>
      ) : (
        <table className="w-full min-w-[760px] text-left text-sm tabular-nums">
          <thead className="text-ink-faint">
            <tr>
              {COLUMNS.map(([k, label]) => (
                <th key={k} aria-sort={key === k ? "descending" : "none"} className="py-1.5 pr-3 font-bold">
                  <button type="button" onClick={() => setKey(k)} className={cx("cursor-pointer", key === k && "text-ink underline")}>
                    {label}
                  </button>
                </th>
              ))}
              <th className="py-1.5 font-bold">Flags</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((r) => (
              <tr key={`${r.task}|${r.provider}|${r.model}`} className="border-t border-canvas-deep">
                {COLUMNS.map(([k]) => (
                  <td key={k} className={cx("py-2 pr-3", k === "task" && "font-bold")}>
                    {cell(r, k)}
                  </td>
                ))}
                <td className="py-2">
                  <span className="flex flex-wrap gap-1">
                    {r.flags.map((f) => (
                      <span key={f} title={flagInfo(f).hint}>
                        <Chip size="sm" tone={flagInfo(f).tone} icon={I.Alert}>
                          {flagInfo(f).label}
                        </Chip>
                      </span>
                    ))}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}

function SlotTable({ slots }) {
  if (!slots.length) return null;
  return (
    <Card className="flex flex-col gap-3 overflow-x-auto">
      <div>
        <Heading as="h2" size="xs">
          Provider requests
        </Heading>
        <p className="m-0 mt-1 text-sm text-ink-faint">Every HTTP request to a model, retries included. A model can fail here even when a later one answered.</p>
      </div>
      <table className="w-full text-left text-sm tabular-nums">
        <thead className="text-ink-faint">
          <tr>
            <th className="py-1.5 pr-3 font-bold">Model</th>
            <th className="py-1.5 pr-3 text-right font-bold">Requests</th>
            <th className="py-1.5 font-bold">Outcomes</th>
          </tr>
        </thead>
        <tbody>
          {slots.map((s) => (
            <tr key={s.slot} className="border-t border-canvas-deep">
              <td className="py-2 pr-3 font-mono text-[13px]">{s.slot}</td>
              <td className="py-2 pr-3 text-right">{s.requests}</td>
              <td className="py-2">
                <span className="flex flex-wrap items-center gap-2">
                  {outcomeText(s.outcomes)}
                  {s.failing && (
                    <Chip size="sm" tone="detour" icon={I.Alert}>
                      Failing
                    </Chip>
                  )}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

export default function Usage({ goals }) {
  useDocumentTitle("AI usage · AdaptiveAI");
  const [days, setDays] = useState(7);
  const [goalId, setGoalId] = useState("");
  const { data, error, loading, reload } = useLoad(() => api.usage(days, goalId || undefined), [days, goalId]);
  const series = useMemo(() => daySeries(data?.by_day, days), [data, days]);
  const goalOptions = [{ value: "", label: "All my goals" }, ...(goals ?? []).map((g) => ({ value: String(g.id), label: goalLabel(g) }))];
  return (
    <Page gap="gap-6">
      <header className="flex flex-col gap-2 px-1 pt-2">
        <Kicker>AI usage</Kicker>
        <Heading as="h1" size="xl">
          What the AI did for you
        </Heading>
        <p className="m-0 max-w-[720px] text-ink-soft">
          Every AI call behind your roadmaps, lessons and tests: how many, how fast, how many failed or fell back to the built-in rules.
          {data?.today?.llm ? ` This server has made ${data.today.llm} model requests today.` : ""}
        </p>
      </header>
      <div className="flex flex-wrap items-end gap-4">
        <ToggleGroup
          label="Period"
          value={days}
          onChange={setDays}
          options={[
            { value: 7, label: "7 days" },
            { value: 30, label: "30 days" },
          ]}
        />
        <SelectField label="Goal" options={goalOptions} value={goalId} onChange={(e) => setGoalId(e.target.value)} className="min-w-[260px]" />
      </div>
      {error ? (
        <ErrorState error={error} onRetry={reload} title="Couldn't load the AI usage" />
      ) : !data || loading ? (
        <Skeleton className="h-[420px] rounded-hero" />
      ) : (
        <>
          <dl className="m-0 grid grid-cols-2 gap-3 md:grid-cols-5">
            {tiles(data.totals).map((t) => (
              <Card key={t.label} pad="sm" radius="tile" className="flex flex-col gap-1">
                <dt className="text-sm font-bold text-ink-faint">{t.label}</dt>
                <dd className="m-0 font-display text-[28px] font-extrabold tabular-nums">{t.value}</dd>
              </Card>
            ))}
          </dl>
          <CallsChart series={series} />
          <TaskTable rows={data.by_task} />
          <SlotTable slots={data.slots} />
        </>
      )}
    </Page>
  );
}
