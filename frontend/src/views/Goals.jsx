// Goals: goal cards with progress and a mini map, and the new-goal form (track, deadline, weekly hours, optional profile).
import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { buildModel, targetConcepts } from "../lib/graph.js";
import { daysLabel, daysUntil, fmtDate, hours, plural } from "../lib/format.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { LEVELS, PROFILE_MAX, goalProfile } from "../lib/plan.js";
import { HOURS_PER_ITEM } from "../lib/rules.js";
import { progress } from "../lib/stats.js";
import * as I from "../ui/icons.jsx";
import {
  Button,
  Callout,
  Card,
  Chip,
  ConicRing,
  EmptyState,
  ErrorState,
  Heading,
  InlineError,
  Kicker,
  Loading,
  SelectField,
  Skeleton,
  TextField,
  cx,
} from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";
import { MiniMap } from "./MiniMap.jsx";

/** "On track" / "Behind" / "Completed" / "Refresher active" chips for a goal. */
function GoalChips({ goal, path }) {
  if (goal.status === "completed")
    return (
      <Chip tone="mastery" icon={I.Check}>
        Completed
      </Chip>
    );
  if (!path) return null;
  const behind = path.pacing.status === "behind";
  return (
    <>
      <Chip tone={behind ? "detourSoft" : "mastery"} icon={behind ? I.Alert : I.Check}>
        {behind ? "Behind" : "On track"}
      </Chip>
      {path.active_branches.length > 0 && (
        <Chip tone="detourSoft" icon={I.Branch}>
          Refresher active
        </Chip>
      )}
    </>
  );
}

function GoalCard({ goal, onOpen }) {
  const { data, error } = useLoad(() => api.path(goal.id), [goal.id]);
  const model = useMemo(() => (data ? buildModel(data) : null), [data]);
  const p = model && progress(model);
  return (
    <Card as="button" type="button" onClick={() => onOpen(goal.id)} className="lift flex w-full cursor-pointer flex-col gap-4 text-left">
      <div className="flex w-full items-start justify-between gap-3">
        <div className="min-w-0">
          <Heading as="p" size="sm">
            {goal.cluster_name}
          </Heading>
          <p className="m-0 mt-1 text-sm text-ink-faint">
            Due {fmtDate(goal.deadline)} · {goal.status === "completed" ? "completed" : daysLabel(daysUntil(goal.deadline))}
          </p>
        </div>
        {p ? (
          <ConicRing value={p.ratio} size={64} thickness={8} label={`${p.done} of ${p.total} concepts done`}>
            <span className="font-display text-sm font-extrabold">{Math.round(p.ratio * 100)}%</span>
          </ConicRing>
        ) : (
          <Skeleton className="size-16 rounded-full" />
        )}
      </div>
      <Card tone="ink" radius="tile" pad="sm" className="w-full">
        {model ? (
          <MiniMap
            ids={model.targets}
            stateOf={(id) => model.nodes[id].state}
            gapOf={(id) => !!model.nodes[id].gap}
            label={`${goal.cluster_name} map`}
            className="h-16 w-full"
          />
        ) : error ? (
          <p className="m-0 py-4 text-center text-xs text-ink-ghost">Couldn't load this goal's map.</p>
        ) : (
          <Skeleton dark className="h-16" />
        )}
      </Card>
      <div className="flex w-full flex-wrap items-center gap-2">
        <GoalChips goal={goal} path={data} />
        {p && (
          <span className="text-[13px] font-semibold text-ink-faint">
            {p.done}/{p.total} concepts done
          </span>
        )}
        <I.ArrowRight className="ml-auto size-[18px] text-ink-faint" />
      </div>
    </Card>
  );
}

function defaultDeadline() {
  const d = new Date();
  d.setDate(d.getDate() + 28);
  return d.toISOString().slice(0, 10);
}

/** Selectable track card (a styled radio). */
function TrackOption({ cluster, checked, onChange }) {
  const targets = targetConcepts(cluster.id);
  const extra = targets.length - cluster.concepts.length;
  return (
    <label
      className={cx(
        "lift flex cursor-pointer flex-col gap-3 rounded-card p-4",
        checked ? "border-2 border-ink bg-butter" : "border-[1.5px] border-line bg-white",
        "has-[input:focus-visible]:outline-3 has-[input:focus-visible]:outline-offset-2 has-[input:focus-visible]:outline-accent"
      )}
    >
      <input type="radio" name="cluster" className="sr-only" checked={checked} onChange={onChange} />
      <span className="flex items-start justify-between gap-2">
        <Heading as="span" size="xs">
          {cluster.name}
        </Heading>
        <span
          aria-hidden="true"
          className={cx("grid size-6 shrink-0 place-items-center rounded-full border-2 border-ink", checked && "bg-ink text-white")}
        >
          {checked && <I.Check className="size-3.5" />}
        </span>
      </span>
      <span className="text-[13px] font-semibold text-ink-faint">
        {plural(cluster.concepts.length, "concept")}
        {extra > 0 ? ` + ${plural(extra, "prerequisite")}` : ""}
      </span>
      <Card tone="ink" radius="tile" pad="none" className="p-2.5">
        <MiniMap ids={targets} label={`${cluster.name} concept graph`} className="h-12 w-full" />
      </Card>
      <span className="text-[13px] text-ink-soft">{cluster.concepts.map((c) => c.name).join(" · ")}</span>
    </label>
  );
}

function NewGoal({ onCreated, first }) {
  const clusters = useLoad(() => api.clusters(), []);
  const [clusterId, setClusterId] = useState(null);
  const [deadline, setDeadline] = useState(defaultDeadline);
  const [weekly, setWeekly] = useState("5");
  const [level, setLevel] = useState("beginner");
  const [background, setBackground] = useState("");
  const [aims, setAims] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (clusters.data && !clusterId) setClusterId(clusters.data[0]?.id ?? null);
  }, [clusters.data, clusterId]);
  const targets = clusterId ? targetConcepts(clusterId) : [];
  const available = (Math.max(deadline ? daysUntil(deadline) : 0, 1) / 7) * Number(weekly || 0);
  const valid = clusterId && deadline && Number(weekly) > 0 && Number(weekly) <= 80;
  const today = new Date().toISOString().slice(0, 10);

  async function create(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onCreated(await api.createGoal(clusterId, deadline, Number(weekly), goalProfile({ level, background, aims })));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Card as="section" aria-labelledby="new-goal" className="flex flex-col gap-5 p-[clamp(20px,3vw,32px)]">
      <div>
        <Kicker>{first ? "Get started" : "New goal"}</Kicker>
        <Heading id="new-goal" size="md">
          What do you want to master?
        </Heading>
      </div>
      {clusters.error ? (
        <ErrorState error={clusters.error} onRetry={clusters.reload} title="Couldn't load the catalogue" />
      ) : !clusters.data ? (
        <Loading label="Loading tracks" className="grid gap-3 md:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-48 rounded-card" />
          ))}
        </Loading>
      ) : (
        <form onSubmit={create} className="flex flex-col gap-6">
          <fieldset className="m-0 border-0 p-0">
            <legend className="sr-only">Track</legend>
            <div className="grid gap-3 md:grid-cols-3">
              {clusters.data.map((cl) => (
                <TrackOption key={cl.id} cluster={cl} checked={cl.id === clusterId} onChange={() => setClusterId(cl.id)} />
              ))}
            </div>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-[220px_180px_1fr] sm:items-end">
            <TextField label="Deadline" type="date" min={today} value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            <TextField
              label="Hours per week"
              type="number"
              min="0.5"
              max="80"
              step="0.5"
              inputMode="decimal"
              value={weekly}
              onChange={(e) => setWeekly(e.target.value)}
            />
            <p className="m-0 text-sm text-ink-faint sm:pb-3">
              {valid
                ? `At most ${plural(targets.length, "module")} (≈ ${hours(targets.length * HOURS_PER_ITEM)}) before the diagnostic removes what you already know. You'd have ≈ ${hours(available)} by the deadline.`
                : "Choose a deadline and weekly hours to see the estimate."}
            </p>
          </div>
          <fieldset className="m-0 flex flex-col gap-3 border-0 p-0">
            <legend className="mb-3 p-0 text-sm font-bold">
              About you <span className="font-medium text-ink-faint">(optional, used to personalise your path and questions)</span>
            </legend>
            <div className="grid gap-4 sm:grid-cols-[220px_1fr_1fr]">
              <SelectField
                label="Level"
                value={level}
                onChange={(e) => setLevel(e.target.value)}
                options={LEVELS.map((l) => ({ value: l, label: l[0].toUpperCase() + l.slice(1) }))}
              />
              <TextField
                label="Background"
                maxLength={PROFILE_MAX}
                placeholder="e.g. two years of Python, new to JavaScript"
                value={background}
                onChange={(e) => setBackground(e.target.value)}
              />
              <TextField
                label="What you want to build"
                maxLength={PROFILE_MAX}
                placeholder="e.g. a full-stack todo app"
                value={aims}
                onChange={(e) => setAims(e.target.value)}
              />
            </div>
          </fieldset>
          <InlineError error={error} />
          <div className="flex flex-wrap items-center gap-4">
            <Button type="submit" arrow loading={busy} disabled={!valid}>
              {busy ? "Preparing diagnostic…" : "Start diagnostic"}
            </Button>
            {targets.length > 0 && <p className="m-0 text-sm text-ink-faint">{targets.length} questions, one per concept. Takes a few minutes.</p>}
          </div>
        </form>
      )}
    </Card>
  );
}

export function Goals({ goals, onOpen, onCreated }) {
  useDocumentTitle("Goals · AdaptiveAI");
  const started = (goals ?? []).filter((g) => g.diagnostic_done);
  const unfinished = (goals ?? []).filter((g) => !g.diagnostic_done);
  return (
    <Page gap="gap-6">
      <header className="flex flex-col gap-2 px-1 pt-2">
        <Kicker>Goals</Kicker>
        <Heading as="h1" size="xl">
          {started.length ? "Your learning goals" : "Set your first goal"}
        </Heading>
        <p className="m-0 max-w-2xl text-[15px] font-medium text-ink-muted">Each goal has its own atlas, pace and detours. Open one to continue.</p>
      </header>
      {goals === null ? (
        <Loading label="Loading goals" className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1].map((i) => (
            <Skeleton key={i} className="h-64 rounded-panel" />
          ))}
        </Loading>
      ) : started.length ? (
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {started.map((g) => (
            <GoalCard key={g.id} goal={g} onOpen={onOpen} />
          ))}
        </div>
      ) : (
        <EmptyState icon={I.Target} title="No goals yet">
          Pick a track below. A short diagnostic tailors the path to what you already know.
        </EmptyState>
      )}
      {unfinished.length > 0 && (
        <Callout>
          {plural(unfinished.length, "goal")} ({unfinished.map((g) => g.cluster_name).join(", ")}) never finished the diagnostic. Diagnostic questions
          are only available when a goal is created, so start a new goal instead.
        </Callout>
      )}
      <NewGoal onCreated={onCreated} first={!started.length} />
    </Page>
  );
}
