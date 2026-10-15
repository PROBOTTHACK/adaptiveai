// Learning command center: resume action, pace, gap banners, knowledge map / route, mastery, milestones, journey.
import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { ACTIONABLE, CLUSTERS, actionInBranch, buildModel, conceptName, isDone, journey, lineage, resumeReason } from "../lib/graph.js";
import { daysLabel, daysUntil, fmtDate, hours, plural } from "../lib/format.js";
import { scrollToId, useDocumentTitle, useLoad } from "../lib/hooks.js";
import { TEST_SIZE } from "../lib/rules.js";
import * as I from "../ui/icons.jsx";
import { Button, Eyebrow, ErrorState, Loading, Meter, Panel, Pill, ProgressRing, Segmented, Skeleton, StatePill, STATE_DOT, cx } from "../ui/kit.jsx";
import { KnowledgeMap, MiniMap } from "./KnowledgeMap.jsx";
import { RouteView } from "./RouteView.jsx";

function ResumePanel({ model, onOpenItem, onCredentials }) {
  const { path, resume } = model;
  const mini = (
    <MiniMap
      ids={model.targets}
      stateOf={(id) => model.nodes[id].state}
      gapOf={(id) => !!model.nodes[id].gap}
      dark
      label={`Goal overview: ${(model.counts.known || 0) + (model.counts.mastered || 0)} of ${model.targets.length} concepts secured`}
      className="h-24 w-full max-w-[220px]"
    />
  );
  if (!resume) {
    const done = path.goal.status === "completed";
    const cert = path.certificates.find((c) => c.cluster_id === path.goal.cluster_id);
    return (
      <section className="relative flex h-full flex-col justify-between gap-6 overflow-hidden rounded-3xl bg-[radial-gradient(120%_120%_at_100%_0%,#0e5649_0%,#151a2d_55%,#0b0f1c_100%)] p-6 text-white shadow-stage sm:flex-row sm:items-end sm:p-8">
        <div>
          <Eyebrow className="text-mastery-300">{done ? "Goal complete" : "Nothing to study"}</Eyebrow>
          <h2 className="mt-3 max-w-xl font-display text-3xl leading-tight sm:text-4xl">
            {done ? `You've mastered ${path.goal.cluster_name}.` : "Your diagnostic covered everything."}
          </h2>
          <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-ink-200">
            {done
              ? "Every module on this path is passed."
              : "Every concept on this goal was recognised in the diagnostic, so there are no modules to take."}
          </p>
          {cert && (
            <Button className="mt-6" size="lg" variant="light" icon={I.Award} onClick={onCredentials}>
              View your credential
            </Button>
          )}
        </div>
        {mini}
      </section>
    );
  }
  const refresher = !!resume.lane;
  const chain = lineage(model, resume);
  return (
    <section
      aria-labelledby="resume-title"
      className={cx(
        "relative flex h-full flex-col gap-6 overflow-hidden rounded-3xl p-6 text-white shadow-stage sm:p-8",
        refresher
          ? "bg-[radial-gradient(120%_120%_at_100%_0%,#6c3e0e_0%,#151a2d_55%,#0b0f1c_100%)]"
          : "bg-[radial-gradient(120%_120%_at_100%_0%,#3a2c92_0%,#151a2d_55%,#0b0f1c_100%)]"
      )}
    >
      <div className="flex flex-col gap-6 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <Eyebrow className={refresher ? "text-detour-300" : "text-signal-300"}>
            {refresher ? "Refresher in progress" : resume.status === "in_progress" ? "Resume learning" : "Up next"}
          </Eyebrow>
          <h2 id="resume-title" className="mt-3 font-display text-3xl leading-tight sm:text-4xl">
            {resume.title}
          </h2>
          <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-ink-200">{resumeReason(model, resume)}</p>
        </div>
        <div className="hidden shrink-0 sm:block">{mini}</div>
      </div>
      {chain.length > 1 && (
        <ol aria-label="Where this refresher returns" className="flex flex-wrap items-center gap-2 text-[12px]">
          {chain.map((it, i) => (
            <li key={it.id} className="flex items-center gap-2">
              {i > 0 && <I.ArrowRight className="size-3.5 text-detour-300" />}
              <span
                className={cx(
                  "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 ring-1 ring-inset",
                  it.status === "paused" ? "bg-detour-400/10 text-detour-200 ring-detour-400/30" : "bg-white/10 text-white ring-white/15"
                )}
              >
                {it.status === "paused" ? <I.Pause className="size-3" /> : <I.Play className="size-3" />}
                {it.title}
                {it.status === "paused" && <span className="text-detour-300/80">· paused</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
      <div className="mt-auto flex flex-wrap items-center gap-x-8 gap-y-4">
        <Button size="lg" variant={refresher ? "detour" : "light"} iconRight={I.ArrowRight} onClick={() => onOpenItem(resume.id)}>
          {resume.status === "in_progress" ? "Continue learning" : refresher ? "Start refresher" : "Start module"}
        </Button>
        <dl className="flex flex-wrap gap-x-6 gap-y-2 text-[13px]">
          <div>
            <dt className="text-ink-400">Concept</dt>
            <dd className="font-medium">{conceptName(resume.concept_id)}</dd>
          </div>
          {model.perItemHours != null && (
            <div>
              <dt className="text-ink-400">Estimated effort</dt>
              <dd className="font-medium tabular-nums">≈ {hours(model.perItemHours)}</dd>
            </div>
          )}
          <div>
            <dt className="text-ink-400">Assessment</dt>
            <dd className="font-medium">Up to {TEST_SIZE} questions</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}

function PacePanel({ path }) {
  const { pacing, goal } = path;
  const behind = pacing.status === "behind";
  const ratio = pacing.hours_available > 0 ? pacing.hours_needed / pacing.hours_available : pacing.hours_needed > 0 ? 2 : 0;
  const sentence =
    pacing.hours_needed === 0
      ? "No modules left on this path."
      : behind
        ? `You need ${hours(pacing.hours_needed)} but have ${hours(pacing.hours_available)} at ${goal.weekly_hours} h/week: ${hours(pacing.hours_needed - pacing.hours_available)} short. Add weekly hours or push the deadline.`
        : `${hours(pacing.hours_needed)} of modules fit into the ${hours(pacing.hours_available)} you have over ${Math.round(pacing.weeks_left * 10) / 10} weeks.`;
  return (
    <Panel className="flex h-full flex-col p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <Eyebrow>Learning pace</Eyebrow>
          <h2 className="mt-1 font-display text-lg text-ink-900">{behind ? "Behind schedule" : "On track"}</h2>
        </div>
        <Pill tone={behind ? "danger" : "mastery"} icon={behind ? I.Alert : I.Check}>
          {behind ? "Behind" : "On track"}
        </Pill>
      </div>
      <div className="mt-5 flex items-center gap-5">
        <ProgressRing value={pacing.progress_pct} size={96} stroke={8} label={`${pacing.progress_pct}% of main modules passed`}>
          <span className="text-center leading-none">
            <span className="block font-display text-2xl tabular-nums text-ink-900">{pacing.progress_pct}%</span>
            <span className="mt-1 block text-[10px] uppercase tracking-wider text-ink-500">passed</span>
          </span>
        </ProgressRing>
        <dl className="grid flex-1 gap-2.5 text-[13px]">
          {[
            ["Modules left", pacing.remaining_items],
            ["Effort left", hours(pacing.hours_needed)],
            ["Time available", hours(pacing.hours_available)],
          ].map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between gap-2 border-b border-ink-100 pb-2 last:border-0 last:pb-0">
              <dt className="text-ink-500">{k}</dt>
              <dd className="font-semibold tabular-nums text-ink-900">{v}</dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="mt-6">
        <div className="flex justify-between text-[12px] text-ink-500">
          <span>Effort vs. time before deadline</span>
          <span className="tabular-nums">{ratio > 1 ? "over capacity" : `${Math.round(ratio * 100)}% used`}</span>
        </div>
        <Meter className="mt-2" value={Math.min(1, ratio)} tone={behind ? "danger" : "signal"} label="Share of available time needed" />
        <p className="mt-3 text-[13px] leading-relaxed text-ink-600">{sentence}</p>
      </div>
      <p className="mt-auto flex items-center gap-2 pt-5 text-[12px] text-ink-500">
        <I.Calendar className="size-4" />
        Due {fmtDate(goal.deadline)} · {daysLabel(daysUntil(goal.deadline))}
      </p>
    </Panel>
  );
}

function GapBanners({ model, onOpenItem, onShowOnMap }) {
  return (
    <div className="space-y-3">
      {model.path.active_branches.map((b) => {
        const branch = model.branches.find((x) => x.id === b.branch_id);
        const target = actionInBranch(model, b.branch_id);
        const left = branch ? branch.items.filter((i) => i.status !== "passed").length : 0;
        return (
          <section
            key={b.branch_id}
            aria-label={`Gap found in ${b.gap_concepts.join(", ")}`}
            className="flex animate-rise flex-col gap-4 rounded-2xl border border-detour-300 bg-[linear-gradient(100deg,var(--color-detour-50),#fff_70%)] p-4 shadow-panel sm:flex-row sm:items-center sm:p-5"
          >
            <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-detour-400 text-ink-950 shadow-[0_8px_20px_-10px_rgb(223_138_12/0.9)]">
              <I.Branch className="size-5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="font-semibold text-ink-900">
                Gap found in {b.gap_concepts.join(", ")}
                {branch && <span className="ml-2 align-middle font-mono text-[11px] font-medium text-detour-700">depth {branch.depth}</span>}
              </p>
              <p className="mt-0.5 text-[14px] text-ink-600">
                “{b.parent_title}” is paused. Pass {plural(left, "refresher module")} and it resumes exactly where you left it.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {target && (
                <Button variant="detour" iconRight={I.ArrowRight} onClick={() => onOpenItem(target.id)}>
                  Start refresher
                </Button>
              )}
              {branch && (
                <Button variant="secondary" icon={I.MapIcon} onClick={() => onShowOnMap(branch.items[0].concept_id)}>
                  Show on map
                </Button>
              )}
            </div>
          </section>
        );
      })}
    </div>
  );
}

const SEG = {
  known: "bg-mastery-300",
  mastered: "bg-mastery-500",
  in_progress: "bg-signal-500",
  available: "bg-signal-400",
  paused: "bg-detour-400",
  locked: "bg-ink-200",
};
const SEG_LABEL = { known: "Known", mastered: "Mastered", in_progress: "In progress", available: "Up next", paused: "Paused", locked: "Locked" };

function MasteryPanel({ model }) {
  const total = model.targets.length;
  const secured = (model.counts.known || 0) + (model.counts.mastered || 0);
  const clusters = Object.values(CLUSTERS).filter((cl) => cl.concepts.some((c) => model.nodes[c]));
  const states = Object.keys(SEG).filter((s) => model.counts[s]);
  return (
    <Panel className="p-6">
      <Eyebrow>Concept mastery</Eyebrow>
      <h2 className="mt-1 font-display text-xl text-ink-900">
        {secured} of {total} concepts secured
      </h2>
      <div
        className="mt-4 flex h-2.5 gap-0.5 overflow-hidden rounded-full bg-ink-100"
        role="img"
        aria-label={states.map((s) => `${SEG_LABEL[s]}: ${model.counts[s]}`).join(", ")}
      >
        {states.map((s) => (
          <span key={s} className={cx("h-full first:rounded-l-full last:rounded-r-full", SEG[s])} style={{ width: `${(model.counts[s] / total) * 100}%` }} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-ink-500">
        {states.map((s) => (
          <li key={s} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={cx("size-2 rounded-full", SEG[s])} />
            {SEG_LABEL[s]} <span className="font-semibold tabular-nums text-ink-800">{model.counts[s]}</span>
          </li>
        ))}
      </ul>
      <div className="mt-6 grid gap-6 sm:grid-cols-2">
        {clusters.map((cl) => (
          <div key={cl.id}>
            <Eyebrow className="text-ink-400">
              {cl.name}
              {cl.id === model.path.goal.cluster_id && <span className="ml-1.5 text-signal-600">· goal</span>}
            </Eyebrow>
            <ul className="mt-2 divide-y divide-ink-100">
              {cl.concepts
                .filter((c) => model.nodes[c])
                .map((c) => {
                  const n = model.nodes[c];
                  return (
                    <li key={c} className="flex items-center gap-2.5 py-2">
                      <span aria-hidden="true" className={cx("size-2 shrink-0 rounded-full", STATE_DOT[n.state])} />
                      <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-ink-800">{n.name}</span>
                      {n.gap && (
                        <Pill tone="detour" icon={I.Branch}>
                          gap
                        </Pill>
                      )}
                      <StatePill state={n.state} />
                    </li>
                  );
                })}
            </ul>
          </div>
        ))}
      </div>
    </Panel>
  );
}

function MilestonesPanel({ model, onCredentials }) {
  const { path } = model;
  const passed = path.items.filter((i) => i.status === "passed").length;
  const cl = CLUSTERS[path.goal.cluster_id];
  const secured = cl.concepts.filter((c) => isDone(model.nodes[c]?.state));
  const cert = path.certificates.find((c) => c.cluster_id === path.goal.cluster_id);
  const merged = model.branches.filter((b) => b.status === "resolved").length;
  return (
    <Panel className="p-6">
      <Eyebrow>Milestones</Eyebrow>
      <ol className="mt-4 space-y-5">
        <li>
          <div className="flex items-baseline justify-between text-[13px]">
            <span className="font-medium text-ink-800">Main modules passed</span>
            <span className="tabular-nums text-ink-500">
              {passed} / {path.items.length}
            </span>
          </div>
          <Meter className="mt-2" value={path.items.length ? passed / path.items.length : 1} label="Main modules passed" />
        </li>
        {model.branches.length > 0 && (
          <li>
            <div className="flex items-baseline justify-between text-[13px]">
              <span className="font-medium text-ink-800">Refreshers merged back</span>
              <span className="tabular-nums text-ink-500">
                {merged} / {model.branches.length}
              </span>
            </div>
            <Meter className="mt-2" tone="detour" value={merged / model.branches.length} label="Refreshers merged" />
          </li>
        )}
        <li className={cx("rounded-xl border p-4", cert ? "border-mastery-200 bg-mastery-50/60" : "border-ink-200 bg-ink-50/60")}>
          <div className="flex items-start gap-3">
            <span className={cx("grid size-9 shrink-0 place-items-center rounded-lg", cert ? "bg-mastery-500 text-white" : "bg-white text-ink-500 ring-1 ring-ink-200")}>
              <I.Award className="size-5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-semibold text-ink-900">{cl.name} certificate</p>
              <p className="text-[12px] text-ink-500">
                {cert
                  ? `Issued ${fmtDate(cert.issued_at)}`
                  : `${secured.length} of ${cl.concepts.length} concepts mastered. Issued automatically when all are.`}
              </p>
            </div>
          </div>
          <ul className="mt-3 flex flex-wrap gap-1.5">
            {cl.concepts.map((c) => (
              <li key={c}>
                <Pill tone={isDone(model.nodes[c]?.state) ? "mastery" : "ink"} icon={isDone(model.nodes[c]?.state) ? I.Check : undefined}>
                  {conceptName(c)}
                </Pill>
              </li>
            ))}
          </ul>
          {cert && (
            <Button className="mt-4" size="sm" variant="secondary" icon={I.Award} onClick={onCredentials}>
              View credential
            </Button>
          )}
        </li>
      </ol>
    </Panel>
  );
}

const JOURNEY = {
  diagnostic: [I.Target, "bg-ink-100 text-ink-600"],
  passed: [I.Check, "bg-mastery-100 text-mastery-700"],
  branch: [I.Branch, "bg-detour-100 text-detour-700"],
  merge: [I.Merge, "bg-detour-100 text-detour-700"],
  complete: [I.Spark, "bg-signal-100 text-signal-700"],
  certificate: [I.Award, "bg-signal-100 text-signal-700"],
};

function JourneyPanel({ model }) {
  const events = useMemo(() => journey(model.path, model).reverse(), [model]);
  const [all, setAll] = useState(false);
  const shown = all ? events : events.slice(0, 5);
  return (
    <Panel className="p-6">
      <Eyebrow>Journey log</Eyebrow>
      <h2 className="mt-1 font-display text-lg text-ink-900">What has happened so far</h2>
      {model.resume && (
        <p className="mt-4 flex items-center gap-2 rounded-xl bg-signal-50 px-3 py-2 text-[13px] text-signal-800">
          <span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-signal-500" />
          <span className="min-w-0 truncate">
            Now: <strong className="font-semibold">{model.resume.title}</strong>
          </span>
        </p>
      )}
      <ol className="relative mt-4 space-y-4 before:absolute before:bottom-3 before:left-[15px] before:top-3 before:w-px before:bg-ink-200">
        {shown.map((e, i) => {
          const [Icon, tone] = JOURNEY[e.kind];
          return (
            <li key={i} className="relative flex gap-3">
              <span className={cx("relative z-10 grid size-8 shrink-0 place-items-center rounded-full ring-4 ring-white", tone)}>
                <Icon className="size-4" />
              </span>
              <div className="min-w-0 pt-1">
                <p className="text-[13px] font-medium text-ink-900">{e.title}</p>
                <p className="text-[12px] text-ink-500">{e.date ? fmtDate(e.date) : e.detail}</p>
              </div>
            </li>
          );
        })}
      </ol>
      {events.length > 5 && (
        <Button className="mt-3" variant="ghost" size="sm" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${events.length}`}
        </Button>
      )}
      <p className="mt-4 text-[11px] leading-relaxed text-ink-400">
        Built from your path's current state, newest first. Only certificates carry dates.
      </p>
    </Panel>
  );
}

function DashboardSkeleton() {
  return (
    <Loading label="Loading your dashboard" className="space-y-8">
      <div className="space-y-3">
        <Skeleton className="h-3 w-24" />
        <Skeleton className="h-9 w-72" />
        <Skeleton className="h-4 w-96 max-w-full" />
      </div>
      <div className="grid gap-6 xl:grid-cols-12">
        <Skeleton className="h-72 rounded-3xl xl:col-span-8" />
        <Skeleton className="h-72 rounded-2xl xl:col-span-4" />
      </div>
      <Skeleton className="h-96 rounded-3xl" />
    </Loading>
  );
}

export default function Dashboard({ goalId, highlightItemId, onOpenItem, onCredentials, onClearHighlight }) {
  const { data: path, error, reload } = useLoad(() => api.path(goalId), [goalId]);
  const model = useMemo(() => (path ? buildModel(path) : null), [path]);
  const [tab, setTab] = useState("map");
  const [focus, setFocus] = useState({ key: 0, id: null });
  useDocumentTitle(path ? `${path.goal.cluster_name} · AdaptiveAI` : "Dashboard · AdaptiveAI");
  useEffect(() => {
    if (highlightItemId) setTab("route");
  }, [highlightItemId]);

  if (error) return <ErrorState error={error} onRetry={reload} title="Couldn't load this goal" />;
  if (!model) return <DashboardSkeleton />;

  const { goal } = path;
  const backItem = highlightItemId ? model.itemById[highlightItemId] : null;
  const showOnMap = (conceptId) => {
    setTab("map");
    setFocus((f) => ({ key: f.key + 1, id: conceptId }));
    requestAnimationFrame(() => scrollToId("knowledge-map"));
  };

  return (
    <div className="animate-rise space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Eyebrow>Learning goal</Eyebrow>
          <h1 className="mt-1 font-display text-3xl tracking-tight text-ink-950 sm:text-[2.6rem] sm:leading-tight">{goal.cluster_name}</h1>
          <p className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-ink-500">
            <span className="inline-flex items-center gap-1.5">
              <I.Calendar className="size-4" />
              Due {fmtDate(goal.deadline)} · {daysLabel(daysUntil(goal.deadline))}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <I.Clock className="size-4" />
              {goal.weekly_hours} h per week
            </span>
            <span className="inline-flex items-center gap-1.5">
              <I.MapIcon className="size-4" />
              {model.targets.length} concepts incl. prerequisites
            </span>
          </p>
        </div>
        {goal.status === "completed" ? (
          <Pill tone="mastery" icon={I.Check}>
            Completed
          </Pill>
        ) : (
          <Pill tone="signal">Active goal</Pill>
        )}
      </header>

      {backItem && (
        <section
          aria-label="Refresher merged"
          className="flex animate-rise flex-col gap-4 rounded-2xl border border-mastery-200 bg-[linear-gradient(100deg,var(--color-mastery-50),#fff_70%)] p-4 shadow-panel sm:flex-row sm:items-center sm:p-5"
        >
          <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-mastery-500 text-white">
            <I.Merge className="size-5" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="font-semibold text-ink-900">Gap closed. You're back on “{backItem.title}”.</p>
            <p className="mt-0.5 text-[14px] text-ink-600">The refresher merged into the module it paused. Retake its assessment to move on.</p>
          </div>
          <div className="flex gap-2">
            {ACTIONABLE.includes(backItem.status) && (
              <Button iconRight={I.ArrowRight} onClick={() => onOpenItem(backItem.id)}>
                Return to module
              </Button>
            )}
            <Button variant="ghost" onClick={onClearHighlight}>
              Dismiss
            </Button>
          </div>
        </section>
      )}

      <div className="grid gap-6 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <ResumePanel model={model} onOpenItem={onOpenItem} onCredentials={onCredentials} />
        </div>
        <div className="xl:col-span-4">
          <PacePanel path={path} />
        </div>
      </div>

      {path.active_branches.length > 0 && <GapBanners model={model} onOpenItem={onOpenItem} onShowOnMap={showOnMap} />}

      <section id="knowledge-map" aria-labelledby="map-title" className="scroll-mt-20 space-y-3 lg:scroll-mt-4">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5">
            <h2 id="map-title" className="font-display text-xl text-ink-950">
              Learning atlas
            </h2>
            <p className="text-[13px] text-ink-500">
              {model.targets.length} concepts · prerequisites flow down into what they unlock · refreshers branch off and merge back
            </p>
          </div>
          <Segmented
            size="sm"
            base="mapview"
            label="Map view"
            value={tab}
            onChange={setTab}
            options={[
              { value: "map", label: "Map", icon: I.MapIcon },
              { value: "route", label: "Route", icon: I.Route },
            ]}
          />
        </div>
        <div role="tabpanel" id="mapview-panel" aria-labelledby={`mapview-tab-${tab}`}>
          {tab === "map" ? (
            <KnowledgeMap
              key={focus.key}
              model={model}
              initialSelected={focus.id}
              onOpenItem={onOpenItem}
              className="h-[72dvh] min-h-[460px] sm:h-[clamp(560px,calc(100dvh-120px),1040px)]"
            />
          ) : (
            <Panel className="p-5 sm:p-7">
              <RouteView model={model} onOpenItem={onOpenItem} highlightItemId={highlightItemId} />
            </Panel>
          )}
        </div>
      </section>

      <div className="grid items-start gap-6 xl:grid-cols-12">
        <div className="xl:col-span-7">
          <MasteryPanel model={model} />
        </div>
        <div className="space-y-6 xl:col-span-5">
          <MilestonesPanel model={model} onCredentials={onCredentials} />
          <JourneyPanel model={model} />
        </div>
      </div>
    </div>
  );
}
