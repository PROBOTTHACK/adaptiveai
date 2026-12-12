// AI usage (M9a): every request the app sent to an AI model, each model on its own and all together (llm_requests),
// plus the agent tasks they served (agent_runs). Read-only, from GET /usage.
import { useContext, useMemo, useState } from "react";
import { api } from "../api.js";
import { AppContext, useDocumentTitle, useLoad } from "../lib/hooks.js";
import { RESULT, daySeries, flagInfo, fmtCount, fmtMs, fmtPct, limitRow, modelLabel, outcomeText, resetText, sortRows, startSteps, tiles, usageState } from "../lib/usage.js";
import * as I from "../ui/icons.jsx";
import { Button, Card, Chip, EmptyState, Heading, Kicker, Meter, SelectField, Skeleton, ToggleGroup, cx } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";

const goalLabel = (g) => g.goal_text || g.cluster_name || `Goal ${g.id}`;

function Flags({ flags }) {
  return (
    <span className="flex flex-wrap gap-1">
      {flags.map((f) => (
        <span key={f} title={flagInfo(f).hint}>
          <Chip size="sm" tone={flagInfo(f).tone} icon={I.Alert}>
            {flagInfo(f).label}
          </Chip>
        </span>
      ))}
    </span>
  );
}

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

/** Model requests per day, stacked by result. Hover (or focus) a day for its numbers; "Table" shows the same rows. */
function RequestsChart({ series }) {
  const [hover, setHover] = useState(null);
  const [asTable, setAsTable] = useState(false);
  const max = Math.max(1, ...series.map((d) => d.requests));
  return (
    <Card className="flex flex-col gap-4" aria-label="Model requests per day">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Heading as="h2" size="xs">
          Model requests per day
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
                <td className="py-1.5 text-right font-bold">{d.requests}</td>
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
                  aria-label={`${d.day}: ${d.requests} requests, ${d.ok} answered, ${d.invalid} invalid, ${d.failed} failed`}
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(null)}
                  onFocus={() => setHover(i)}
                  onBlur={() => setHover(null)}
                  className={cx("flex h-full flex-1 cursor-default flex-col justify-end rounded-t-[4px] outline-none", hover === i && "bg-canvas")}
                >
                  <div className="mx-auto flex w-[min(28px,70%)] flex-col-reverse gap-[2px]">
                    {RESULT.map((r) =>
                      d[r.key] > 0 ? (
                        <div key={r.key} className="w-full last:rounded-t-[4px]" style={{ height: `${(d[r.key] / max) * 160}px`, background: r.color }} />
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
                <p className="m-0 tabular-nums">{series[hover].requests} requests</p>
                {RESULT.map((r) => (
                  <p key={r.key} className="m-0 flex items-center gap-1.5 tabular-nums">
                    <span aria-hidden="true" className="inline-block size-2 rounded-full" style={{ background: r.color }} />
                    {r.label}: {series[hover][r.key]}
                  </p>
                ))}
              </div>
            )}
          </div>
          {series.length <= 10 && (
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

/** A sortable table: `columns` = [key, label, format?]; `extra(row)` renders the last cell. */
function SortTable({ title, hint, rows, columns, rowKey, extra, extraLabel, empty, initial }) {
  const [key, setKey] = useState(initial);
  const sorted = useMemo(() => sortRows(rows, key), [rows, key]);
  return (
    <Card className="flex flex-col gap-3 overflow-x-auto">
      <div>
        <Heading as="h2" size="xs">
          {title}
        </Heading>
        {hint && <p className="m-0 mt-1 text-sm text-ink-faint">{hint}</p>}
      </div>
      {rows.length === 0 ? (
        <p className="m-0 text-ink-muted">{empty}</p>
      ) : (
        <table className="w-full min-w-[760px] text-left text-sm tabular-nums">
          <thead className="text-ink-faint">
            <tr>
              {columns.map(([k, label]) => (
                <th key={k} aria-sort={key === k ? "descending" : "none"} className={cx("py-1.5 pr-3 font-bold", k === columns[0][0] && "sticky left-0 bg-white")}>
                  <button type="button" onClick={() => setKey(k)} className={cx("cursor-pointer", key === k && "text-ink underline")}>
                    {label}
                  </button>
                </th>
              ))}
              {extra && <th className="py-1.5 font-bold">{extraLabel}</th>}
            </tr>
          </thead>
          <tbody>
            {sorted.map((r) => (
              <tr key={rowKey(r)} className="border-t border-canvas-deep">
                {columns.map(([k, , fmt], i) => (
                  <td key={k} className={cx("py-2 pr-3", i === 0 && "sticky left-0 bg-white font-bold")}>
                    {fmt ? fmt(r) : r[k]}
                  </td>
                ))}
                {extra && <td className="py-2">{extra(r)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}

const MODEL_COLUMNS = [
  ["model", "Model", (r) => <span className="font-mono text-[13px]">{modelLabel(r)}</span>],
  ["requests", "Requests"],
  ["ok_rate", "Answered", (r) => fmtPct(r.ok_rate)],
  ["failed", "Failed"],
  ["p95_ms", "p95", (r) => fmtMs(r.p95_ms)],
  ["tokens_in", "Tokens in", (r) => fmtCount(r.tokens_in)],
  ["tokens_out", "Tokens out", (r) => fmtCount(r.tokens_out)],
];
const TASK_COLUMNS = [
  ["task", "Task"],
  ["provider", "Answered by", (r) => [r.provider, r.model].filter(Boolean).join(" / ")],
  ["calls", "Calls"],
  ["ok_rate", "OK", (r) => fmtPct(r.ok_rate)],
  ["fallback", "Fallbacks"],
  ["p95_ms", "p95", (r) => fmtMs(r.p95_ms)],
  ["tokens_in", "Tokens in", (r) => fmtCount(r.tokens_in)],
];

function ProviderTiles({ providers }) {
  if (!providers.length) return null;
  return (
    <ul className="m-0 grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 lg:grid-cols-4" aria-label="By provider">
      {providers.map((p) => (
        <li key={p.provider}>
          <Card pad="sm" radius="tile" className="flex flex-col gap-1">
            <span className="text-sm font-bold capitalize text-ink-faint">{p.provider}</span>
            <span className="font-display text-[24px] font-extrabold tabular-nums">{fmtCount(p.requests)} requests</span>
            <span className="text-sm text-ink-soft">
              {fmtPct(p.ok_rate)} answered · {p.failed} failed · {p.models} {p.models === 1 ? "model" : "models"}
            </span>
          </Card>
        </li>
      ))}
    </ul>
  );
}

// Free-tier daily limits per model (llm/caps.py): used today vs the configured cap, or "limit reached" after a
// daily-quota 429. A reached model is skipped until its reset; the next model in its chain answers instead.
function DailyLimits({ limits }) {
  if (!limits?.length) return null;
  return (
    <Card pad="md" className="flex flex-col gap-3" aria-label="Daily limits">
      <div className="flex flex-col gap-1">
        <Heading as="h2" size="xs">
          Daily limits
        </Heading>
        <p className="m-0 text-sm text-ink-faint">
          Free tiers allow a number of requests per model per day. A model that reaches its limit is skipped until it resets.
        </p>
      </div>
      <ul className="m-0 flex list-none flex-col gap-3 p-0">
        {limits.map((l) => {
          const row = limitRow(l);
          return (
            <li key={`${l.provider}|${l.model}`} className="flex flex-col gap-1.5">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-bold">{modelLabel(l)}</span>
                {row.reached && (
                  <Chip size="sm" tone="detour" icon={I.Alert}>
                    Daily limit reached
                  </Chip>
                )}
                <span className="ml-auto tabular-nums text-ink-soft">{row.value}</span>
                <span className="text-ink-faint">· {resetText(l.resets_at)}</span>
              </div>
              {row.share !== null && <Meter value={row.share} tone={row.tone} label={`${modelLabel(l)}: ${row.value}`} />}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function Tiles({ items, ghost = false }) {
  return (
    <dl className="m-0 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6" aria-hidden={ghost || undefined}>
      {items.map((t) => (
        <Card key={t.label} pad="sm" radius="tile" className={cx("flex flex-col gap-1", ghost && "opacity-50")}>
          <dt className="text-sm font-bold text-ink-faint">{t.label}</dt>
          <dd className={cx("m-0 font-display text-[26px] font-extrabold tabular-nums", ghost && "text-ink-faint")}>{t.value}</dd>
        </Card>
      ))}
    </dl>
  );
}

// Shown instead of the dashboard when nothing has been recorded (or the numbers can't be read): same place, same shape.
function NoUsage({ state, error, onRetry, limits }) {
  const failed = state === "error";
  return (
    <>
      <Tiles items={tiles()} ghost />
      <EmptyState
        icon={I.Database}
        title={failed ? "AI usage isn't available right now" : "No AI usage recorded yet"}
        className="py-12"
        action={
          <Button variant="primary" size="sm" icon={I.Refresh} onClick={onRetry}>
            Check again
          </Button>
        }
      >
        <p className="m-0">
          As soon as the app asks a model for something (a roadmap, a lesson, questions), each request shows up here, model by
          model.
        </p>
        <ol className="m-0 mt-5 flex list-none flex-col gap-3 p-0 text-left">
          {startSteps(state).map((s, i) => (
            <li key={s.key} className="flex items-start gap-3">
              <span className="grid size-7 shrink-0 place-items-center rounded-full bg-canvas-deep text-xs font-extrabold text-ink-soft">
                {i + 1}
              </span>
              <span>
                <span className="block font-bold text-ink-soft">{s.title}</span>
                <span className="block">{s.text}</span>
              </span>
            </li>
          ))}
        </ol>
        {failed && error?.message && <p className="m-0 mt-4 text-xs text-ink-faint">Details: {error.message}</p>}
      </EmptyState>
      <DailyLimits limits={limits} />
    </>
  );
}

export default function Usage({ goals }) {
  useDocumentTitle("AI usage · Adaptive AI");
  const admin = Boolean(useContext(AppContext)?.user?.is_admin); // the whole app is admin-only (ADMIN_EMAILS)
  const [days, setDays] = useState(7);
  const [scope, setScope] = useState(admin ? "all" : "mine");
  const [goalId, setGoalId] = useState("");
  const { data, error, loading, reload } = useLoad(() => api.usage(days, goalId || undefined, scope), [days, goalId, scope]);
  const req = data?.requests;
  const state = loading ? null : usageState(data, error);
  const series = useMemo(() => daySeries(req?.by_day, days), [req, days]);
  const goalOptions = [{ value: "", label: "All goals" }, ...(goals ?? []).map((g) => ({ value: String(g.id), label: goalLabel(g) }))];
  return (
    <Page gap="gap-6">
      <header className="flex flex-col gap-2 px-1 pt-2">
        <Kicker>AI usage</Kicker>
        <Heading as="h1" size="xl">
          Every AI request, model by model
        </Heading>
        <p className="m-0 max-w-[760px] text-ink-soft">
          Each request sent to a model is counted on its own, including retries and models that failed before another one answered.
          {data?.today?.llm ? ` Since the server started today it has sent ${data.today.llm} model requests.` : ""}
        </p>
      </header>
      <div className="flex flex-wrap items-end gap-4">
        {admin && (
          <ToggleGroup
            label="Whose calls"
            value={scope}
            onChange={setScope}
            options={[
              { value: "all", label: "Whole app" },
              { value: "mine", label: "My goals" },
            ]}
          />
        )}
        <ToggleGroup
          label="Period"
          value={days}
          onChange={setDays}
          options={[
            { value: 7, label: "7 days" },
            { value: 30, label: "30 days" },
          ]}
        />
        <SelectField label="Goal" options={goalOptions} value={goalId} onChange={(e) => setGoalId(e.target.value)} className="min-w-[240px]" />
      </div>
      {state === null ? (
        <Skeleton className="h-[420px] rounded-hero" />
      ) : state !== "ready" ? (
        <NoUsage state={state} error={error} onRetry={reload} limits={data?.limits} />
      ) : (
        <>
          <Tiles items={tiles(req.totals, data.tasks.totals)} />
          <ProviderTiles providers={req.by_provider} />
          <DailyLimits limits={data.limits} />
          <RequestsChart series={series} />
          <SortTable
            title="By model"
            hint="Each model on its own. Outcomes show the HTTP code of failures: 401 bad key, 403 no free access, 404 unknown model, 429 rate limit."
            rows={req.by_model}
            columns={MODEL_COLUMNS}
            rowKey={(r) => `${r.provider}|${r.model}`}
            extraLabel="Outcomes"
            extra={(r) => (
              <span className="flex flex-wrap items-center gap-2">
                {outcomeText(r.outcomes)}
                <Flags flags={r.flags} />
              </span>
            )}
            empty="No model requests in this period (in mock mode the app makes none)."
            initial="requests"
          />
          <SortTable
            title="By task"
            hint="What the requests were for: one row per agent task and the provider that finally answered."
            rows={data.tasks.by_task}
            columns={TASK_COLUMNS}
            rowKey={(r) => `${r.task}|${r.provider}|${r.model}`}
            extraLabel="Flags"
            extra={(r) => <Flags flags={r.flags} />}
            empty="No agent tasks in this period."
            initial="calls"
          />
        </>
      )}
    </Page>
  );
}
