// Goal dashboard: up next, pace, the learning path (map / route) and four summary cards.
import { useMemo, useState } from "react";
import { api } from "../api.js";
import { ACTIONABLE, actionInBranch, buildModel, journey } from "../lib/graph.js";
import { daysLabel, daysUntil, fmtDate, hours, pct, plural } from "../lib/format.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { PASS_OVERALL } from "../lib/rules.js";
import { detours, moduleScores, pace, pathMix, skipped } from "../lib/stats.js";
import * as I from "../ui/icons.jsx";
import {
  Button,
  Card,
  Chip,
  ConicRing,
  Dot,
  ErrorState,
  Heading,
  IconDisc,
  Kicker,
  Loading,
  Meter,
  Skeleton,
  StackBar,
  StatRows,
  cx,
} from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";
import { AtlasSection } from "./Atlas.jsx";
import { UpNextHero } from "./NextUp.jsx";
import { MonitorPanel } from "./Roadmap.jsx";

const dueLine = (goal) => `Due ${fmtDate(goal.deadline)} · ${daysLabel(daysUntil(goal.deadline))}`;

function GoalHeader({ model, onOpenSchedule }) {
  const { goal } = model.path;
  const roadmap = model.kind === "roadmap";
  const meta = [
    [I.Calendar, dueLine(goal)],
    [I.Clock, `${goal.weekly_hours} h per week`],
    [I.Branch, roadmap ? `${model.targets.length} topics in your roadmap` : `${model.targets.length} concepts incl. prerequisites`],
  ];
  return (
    <header className="flex flex-wrap items-end justify-between gap-3 px-1 pt-2">
      <div className="flex min-w-0 flex-col gap-2">
        <Kicker>Learning goal</Kicker>
        <Heading as="h1" size="xl">
          {goal.cluster_name}
        </Heading>
        <ul className="m-0 flex list-none flex-wrap gap-x-5 gap-y-2 p-0 text-[15px] font-medium text-ink-muted">
          {meta.map(([Icon, text]) => (
            <li key={text} className="flex items-center gap-1.5">
              <Icon className="size-4" />
              {text}
            </li>
          ))}
        </ul>
        {roadmap && onOpenSchedule && (
          <div>
            <Button size="sm" variant="outline" icon={I.Calendar} onClick={onOpenSchedule}>
              Weekly schedule, sources and reviews
            </Button>
          </div>
        )}
      </div>
      {goal.status === "completed" ? (
        <Chip tone="mastery" icon={I.Check}>
          Completed
        </Chip>
      ) : (
        <Chip dot="bg-accent">Active goal</Chip>
      )}
    </header>
  );
}

function PaceCard({ path }) {
  const { pacing, goal } = path;
  const p = pace(pacing);
  const sentence =
    pacing.hours_needed === 0
      ? "No modules left on this path."
      : p.behind
        ? `You need ${hours(pacing.hours_needed)} but have ${hours(pacing.hours_available)} at ${goal.weekly_hours} h/week: ${hours(pacing.hours_needed - pacing.hours_available)} short. Add weekly hours or push the deadline.`
        : `${hours(pacing.hours_needed)} of remaining work fits into the ${hours(pacing.hours_available)} you have over ${Math.round(pacing.weeks_left * 10) / 10} weeks.`;
  return (
    <Card radius="hero" pad="none" className="box-border flex min-w-0 flex-col gap-[18px] p-[26px]">
      <div className="flex items-start justify-between gap-2.5">
        <div>
          <Kicker>Learning pace</Kicker>
          <Heading size="sm">{p.behind ? "Behind schedule" : "On track"}</Heading>
        </div>
        <Chip tone={p.behind ? "detourSoft" : "mastery"} icon={p.behind ? I.Alert : I.Check}>
          {p.behind ? "Behind" : "On track"}
        </Chip>
      </div>
      <div className="flex flex-wrap items-center gap-[22px]">
        <ConicRing value={pacing.progress_pct / 100} label={`${pacing.progress_pct}% of main modules passed`}>
          <span className="font-display text-3xl font-extrabold leading-none">{pacing.progress_pct}%</span>
          <span className="text-[11px] font-bold tracking-[0.1em] text-ink-faint">DONE</span>
        </ConicRing>
        <StatRows
          className="flex-[1_1_150px]"
          rows={[
            ["Stops left", pacing.remaining_items],
            ["Effort left", hours(pacing.hours_needed)],
            ["Time available", hours(pacing.hours_available)],
          ]}
        />
      </div>
      <div className="flex flex-col gap-2">
        <div className="flex justify-between text-sm text-ink-faint">
          <span>Effort vs. time before deadline</span>
          <span className="font-bold text-ink">{p.over ? "over capacity" : `${Math.round(p.ratio * 100)}% used`}</span>
        </div>
        <Meter size="md" value={Math.min(1, p.ratio)} tone={p.behind ? "detour" : "accent"} label="Share of available time needed" />
        <p className="m-0 text-[15px] text-ink-soft">{sentence}</p>
      </div>
      <p className="m-0 mt-auto flex items-center gap-2 border-t border-canvas-deep pt-3 text-sm text-ink-faint">
        <I.Calendar className="size-4" />
        {dueLine(goal)}
      </p>
    </Card>
  );
}

function MergedBanner({ item, onOpenItem, onDismiss }) {
  return (
    <Card
      as="section"
      aria-label="Refresher merged"
      tone="mint"
      radius="card"
      className="flex animate-rise flex-col gap-4 sm:flex-row sm:items-center"
    >
      <IconDisc icon={I.Check} size="lg" className="bg-ink text-white" />
      <div className="min-w-0 flex-1">
        <Heading as="p" size="xs">
          Gap closed. You're back on “{item.title}”.
        </Heading>
        <p className="m-0 mt-0.5 text-ink-soft">The refresher merged into the module it paused. Retake its assessment to move on.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {ACTIONABLE.includes(item.status) && (
          <Button size="md" arrow onClick={() => onOpenItem(item.id)}>
            Return to module
          </Button>
        )}
        <Button size="md" variant="outline" onClick={onDismiss}>
          Dismiss
        </Button>
      </div>
    </Card>
  );
}

/** White summary card with a kicker and a title line. */
function SummaryCard({ kicker, title, children, className }) {
  return (
    <Card as="section" className={cx("flex flex-col gap-4", className)}>
      <div>
        <Kicker>{kicker}</Kicker>
        <Heading as="h2" size="sm">
          {title}
        </Heading>
      </div>
      {children}
    </Card>
  );
}

function QuizPerformance({ model }) {
  const { rows, average } = moduleScores(model);
  return (
    <SummaryCard kicker="Quiz performance" title={average == null ? "No quizzes passed yet" : `Average ${pct(average)}`}>
      {rows.map((r) => (
        <div key={r.id} className="flex flex-col gap-1.5">
          <div className="flex justify-between gap-2.5 text-sm">
            <span className="font-semibold">{r.title}</span>
            <span className="font-extrabold tabular-nums">{pct(r.score)}</span>
          </div>
          <Meter value={r.score} tone={r.score >= PASS_OVERALL ? "mastery" : "detour"} label={`${r.title} score`} />
          {r.afterDetour && <p className="m-0 text-[13px] font-semibold text-detour-deep">Passed after a detour</p>}
        </div>
      ))}
      <p className="m-0 mt-auto text-[13px] text-ink-faint">
        Best recorded score per passed module. Pass mark {PASS_OVERALL * 100}%. Concepts you tested out of have no quiz score.
      </p>
    </SummaryCard>
  );
}

const MIX_COLOR = { known: "bg-known", mastered: "bg-mastery", active: "bg-accent", locked: "bg-track-strong" };

function PathAdapted({ model }) {
  const mix = pathMix(model);
  const saved = skipped(model);
  return (
    <SummaryCard kicker="How the path adapted" title={`${plural(saved.n, "concept")} skipped, ≈ ${hours(saved.hours)} saved`}>
      <StackBar
        label={mix.map((m) => `${m.n} ${m.label}`).join(", ")}
        parts={mix.map((m) => ({ n: m.n, label: m.label, className: MIX_COLOR[m.key] }))}
      />
      <div className="grid grid-cols-2 gap-2.5">
        {mix.map((m) => (
          <div key={m.key} className="flex flex-col gap-0.5 rounded-[18px] bg-canvas px-3.5 py-3">
            <div className="flex items-center gap-2">
              <Dot size="md" className={MIX_COLOR[m.key]} />
              <span className="font-display text-2xl font-extrabold leading-[1.1]">{m.n}</span>
            </div>
            <div className="text-sm font-semibold text-ink-muted">{m.label}</div>
          </div>
        ))}
      </div>
    </SummaryCard>
  );
}

function Detours({ model, onOpenItem, onOpenPath }) {
  const list = detours(model, model.graph.name);
  return (
    <SummaryCard kicker="Detours" title={list.length ? `${plural(list.length, "detour")} taken` : "No detours yet"}>
      {list.length === 0 && <p className="m-0 text-ink-soft">When a quiz traces a miss to a weak prerequisite, a short refresher opens here.</p>}
      {list.map((d) => {
        const target = d.active ? actionInBranch(model, d.id) : null;
        return (
          <Card key={d.id} tone={d.active ? "detour" : "detourWash"} radius="card" pad="none" className="flex flex-col gap-2 px-4 py-3.5">
            <div className="flex items-center justify-between gap-2.5">
              <span className="font-extrabold">Gap found in {d.gaps.join(", ")}</span>
              <Chip size="sm" tone={d.active ? "detour" : "mint"}>
                {d.active ? "In progress" : "Merged back"}
              </Chip>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 text-[13px] font-semibold text-ink-soft">
              <span className="rounded-[10px] bg-white px-2 py-0.5">{d.from}</span>
              <I.ArrowRight className="size-3.5 text-detour-ink" />
              <span className="rounded-[10px] bg-white px-2 py-0.5">traced to {d.gaps.join(", ")}</span>
            </div>
            <p className="m-0 text-[13px] text-ink-muted">
              {d.active ? `“${d.from}” is paused until you pass ${plural(d.left, "refresher module")}.` : `Gap closed. “${d.from}” resumed.`}
            </p>
            {target && (
              <Button size="sm" variant="detour" arrow className="self-start" onClick={() => onOpenItem(target.id)}>
                Take the detour
              </Button>
            )}
          </Card>
        );
      })}
      <Button size="md" variant="outline" block className="mt-auto" onClick={onOpenPath}>
        See them on the atlas
      </Button>
    </SummaryCard>
  );
}

const JOURNEY = {
  diagnostic: [I.Target, "bg-canvas-deep text-ink-soft"],
  passed: [I.Check, "bg-mint text-mastery-deep"],
  branch: [I.Branch, "bg-peach text-detour-deep"],
  merge: [I.Branch, "bg-peach text-detour-deep"],
  complete: [I.Award, "bg-butter text-ink"],
  certificate: [I.Award, "bg-butter text-ink"],
};

function JourneyLog({ model }) {
  const events = useMemo(() => journey(model.path, model).reverse(), [model]);
  const [all, setAll] = useState(false);
  const shown = all ? events : events.slice(0, 5);
  return (
    <SummaryCard kicker="Journey log" title="What has happened so far">
      <ol className="relative m-0 flex list-none flex-col gap-4 p-0 before:absolute before:bottom-3 before:left-[15px] before:top-3 before:w-px before:bg-line">
        {shown.map((e, i) => {
          const [Icon, tone] = JOURNEY[e.kind];
          return (
            <li key={i} className="relative flex gap-3">
              <IconDisc icon={Icon} size="sm" className={cx("relative z-10 ring-4 ring-white", tone)} />
              <div className="min-w-0 pt-1">
                <p className="m-0 text-sm font-semibold">{e.title}</p>
                <p className="m-0 text-[13px] text-ink-faint">{e.date ? fmtDate(e.date) : e.detail}</p>
              </div>
            </li>
          );
        })}
      </ol>
      {events.length > 5 && (
        <Button size="sm" variant="ghost" className="self-start" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${events.length}`}
        </Button>
      )}
      <p className="m-0 mt-auto text-xs text-ink-faint">Built from your path's current state, newest first. Only certificates carry dates.</p>
    </SummaryCard>
  );
}

function DashboardSkeleton() {
  return (
    <Loading label="Loading your dashboard">
      <Page>
        <Skeleton className="h-28 w-[min(520px,100%)]" />
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.85fr)_minmax(280px,1fr)]">
          <Skeleton className="h-[420px] rounded-hero" />
          <Skeleton className="h-[420px] rounded-hero" />
        </div>
        <Skeleton className="h-[600px] rounded-panel" />
      </Page>
    </Loading>
  );
}

export default function Dashboard({ goalId, highlightItemId, onOpenItem, onCredentials, onOpenPath, onClearHighlight, onOpenSchedule }) {
  const { data: path, error, reload } = useLoad(() => api.path(goalId), [goalId]);
  const model = useMemo(() => (path ? buildModel(path) : null), [path]);
  useDocumentTitle(path ? `${path.goal.cluster_name} · Adaptive AI` : "Dashboard · Adaptive AI");
  if (error)
    return (
      <Page>
        <ErrorState error={error} onRetry={reload} title="Couldn't load this goal" />
      </Page>
    );
  if (!model) return <DashboardSkeleton />;
  const backItem = highlightItemId ? model.itemById[highlightItemId] : null;
  return (
    <Page>
      <GoalHeader model={model} onOpenSchedule={onOpenSchedule} />
      {backItem && <MergedBanner item={backItem} onOpenItem={onOpenItem} onDismiss={onClearHighlight} />}
      <div className="grid items-stretch gap-5 lg:grid-cols-[minmax(0,1.85fr)_minmax(280px,1fr)]">
        <UpNextHero model={model} onOpenItem={onOpenItem} onCredentials={onCredentials} />
        <PaceCard path={path} />
      </div>
      {model.kind === "roadmap" && <MonitorPanel goalId={goalId} version={path.version} onChanged={reload} />}
      <div className="mt-2">
        <AtlasSection
          model={model}
          title="Your learning path"
          highlightItemId={highlightItemId}
          onOpenItem={onOpenItem}
          onCredentials={onCredentials}
        />
      </div>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(340px,100%),1fr))] gap-5">
        <QuizPerformance model={model} />
        <PathAdapted model={model} />
        <Detours model={model} onOpenItem={onOpenItem} onOpenPath={onOpenPath} />
        <JourneyLog model={model} />
      </div>
    </Page>
  );
}
