// Login (split hero) and Goals (goal cards + new-goal composer).
import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { ALL_CONCEPTS, CLUSTERS, buildModel, targetConcepts } from "../lib/graph.js";
import { daysLabel, daysUntil, fmtDate, hours, plural } from "../lib/format.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { HOURS_PER_ITEM } from "../lib/rules.js";
import * as I from "../ui/icons.jsx";
import { Logo } from "../ui/Shell.jsx";
import { Button, EmptyState, ErrorState, Eyebrow, InlineError, Loading, Panel, Pill, ProgressRing, Skeleton, cx, focusRing } from "../ui/kit.jsx";
import { MiniMap } from "./KnowledgeMap.jsx";

const INPUT =
  "block w-full rounded-xl border border-ink-200 bg-white px-4 text-[15px] text-ink-900 shadow-[inset_0_1px_2px_rgb(17_22_41/0.04)] transition-[border-color,box-shadow] placeholder:text-ink-400 hover:border-ink-300 focus:border-signal-500 focus:shadow-[0_0_0_3px_rgb(110_91_245/0.2)] focus:outline-none";

export function Login({ onLogin }) {
  const [name, setName] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  useDocumentTitle("Sign in · AdaptiveAI");
  const clusters = Object.values(CLUSTERS);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onLogin(await api.login(name.trim()));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-paper lg:grid lg:grid-cols-[1.1fr_1fr]">
      <section className="relative overflow-hidden bg-ink-950 bg-[radial-gradient(90%_70%_at_0%_0%,#2c226d_0%,transparent_60%),radial-gradient(70%_60%_at_100%_100%,#6c3e0e_0%,transparent_55%)] px-6 py-10 text-white sm:px-10 lg:flex lg:min-h-screen lg:flex-col lg:justify-between lg:p-14">
        <Logo />
        <div className="mt-12 lg:mt-0">
          <Eyebrow className="text-signal-300">Adaptive learning</Eyebrow>
          <h1 className="mt-4 max-w-lg font-display text-4xl leading-[1.08] tracking-tight sm:text-5xl">Learning that reroutes around your gaps.</h1>
          <p className="mt-5 max-w-md text-[15px] leading-relaxed text-ink-300">
            Pick a goal and a deadline. A short diagnostic skips what you already know. When a test exposes a weak prerequisite, a refresher branches
            off and merges you straight back into the module you paused.
          </p>
        </div>
        <figure className="mt-10 max-w-md rounded-2xl border border-white/10 bg-white/[0.03] p-5 lg:mt-0">
          <MiniMap ids={ALL_CONCEPTS} dark label="Concept catalogue graph" className="h-24 w-full" />
          <figcaption className="mt-3 text-[12px] leading-relaxed text-ink-400">
            The catalogue: {ALL_CONCEPTS.length} concepts across {clusters.length} tracks ({clusters.map((c) => c.name).join(", ")}), linked by their
            prerequisites.
          </figcaption>
        </figure>
      </section>
      <section className="flex items-center justify-center px-6 py-12 sm:px-10">
        <form onSubmit={submit} className="w-full max-w-sm animate-rise" noValidate>
          <h2 className="font-display text-3xl text-ink-950">Welcome</h2>
          <p className="mt-2 text-[15px] text-ink-500">Enter your name to start, or to pick up where you left off.</p>
          <label className="mt-8 block">
            <span className="text-[13px] font-medium text-ink-700">Your name</span>
            <input
              className={cx(INPUT, "mt-2 h-12")}
              placeholder="e.g. Ada"
              value={name}
              maxLength={80}
              autoComplete="name"
              onChange={(e) => setName(e.target.value)}
              autoFocus
            />
          </label>
          {error && (
            <div className="mt-4">
              <InlineError error={error} />
            </div>
          )}
          <Button type="submit" size="lg" className="mt-6 w-full" loading={busy} disabled={!name.trim()} iconRight={I.ArrowRight}>
            Continue
          </Button>
          <p className="mt-6 flex gap-2 text-[12px] leading-relaxed text-ink-500">
            <I.Info className="mt-0.5 size-4 shrink-0" />
            No password. This is a Lite demo: your name is your account, so anyone using the same name sees the same progress.
          </p>
        </form>
      </section>
    </div>
  );
}

function GoalCard({ goal, onOpen }) {
  const { data, error } = useLoad(() => api.path(goal.id), [goal.id]);
  const model = useMemo(() => (data ? buildModel(data) : null), [data]);
  const behind = data?.pacing.status === "behind";
  return (
    <button
      type="button"
      onClick={() => onOpen(goal.id)}
      className={cx(
        "group flex w-full flex-col rounded-2xl border border-ink-200/80 bg-white p-5 text-left shadow-panel transition-[box-shadow,transform,border-color] duration-200 hover:-translate-y-0.5 hover:border-ink-300 hover:shadow-lift",
        focusRing
      )}
    >
      <div className="flex w-full items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-display text-xl text-ink-950">{goal.cluster_name}</p>
          <p className="mt-0.5 text-[12px] text-ink-500">
            Due {fmtDate(goal.deadline)} · {goal.status === "completed" ? "completed" : daysLabel(daysUntil(goal.deadline))}
          </p>
        </div>
        {model ? (
          <ProgressRing value={data.pacing.progress_pct} size={48} stroke={5} tone={goal.status === "completed" ? "mastery" : "signal"} label={`${data.pacing.progress_pct}% passed`}>
            <span className="text-[11px] font-semibold tabular-nums text-ink-800">{data.pacing.progress_pct}%</span>
          </ProgressRing>
        ) : (
          <Skeleton className="size-12 rounded-full" />
        )}
      </div>
      <div className="mt-4 w-full rounded-xl bg-ink-950 p-3">
        {model ? (
          <MiniMap
            ids={model.targets}
            stateOf={(id) => model.nodes[id].state}
            gapOf={(id) => !!model.nodes[id].gap}
            dark
            label={`${goal.cluster_name} map`}
            className="h-16 w-full"
          />
        ) : error ? (
          <p className="py-4 text-center text-[12px] text-ink-400">Couldn't load this goal's map.</p>
        ) : (
          <Skeleton dark className="h-16" />
        )}
      </div>
      <div className="mt-4 flex w-full flex-wrap items-center gap-2">
        {model && goal.status !== "completed" && (
          <Pill tone={behind ? "danger" : "mastery"} icon={behind ? I.Alert : I.Check}>
            {behind ? "Behind" : "On track"}
          </Pill>
        )}
        {goal.status === "completed" && (
          <Pill tone="mastery" icon={I.Check}>
            Completed
          </Pill>
        )}
        {data?.active_branches.length > 0 && (
          <Pill tone="detour" icon={I.Branch}>
            Refresher active
          </Pill>
        )}
        {model && (
          <span className="text-[12px] text-ink-500">
            {(model.counts.known || 0) + (model.counts.mastered || 0)}/{model.targets.length} concepts secured
          </span>
        )}
        <I.ArrowRight className="ml-auto size-4 text-ink-400 transition-transform group-hover:translate-x-0.5 group-hover:text-ink-700" />
      </div>
    </button>
  );
}

function defaultDeadline() {
  const d = new Date();
  d.setDate(d.getDate() + 28);
  return d.toISOString().slice(0, 10);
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
  const days = deadline ? daysUntil(deadline) : 0;
  const available = (Math.max(days, 1) / 7) * Number(weekly || 0);
  const valid = clusterId && deadline && Number(weekly) > 0 && Number(weekly) <= 80;
  const today = new Date().toISOString().slice(0, 10);

  async function create(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onCreated(await api.createGoal(clusterId, deadline, Number(weekly), { level, background: background.trim(), aims: aims.trim() }));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Panel as="section" aria-labelledby="new-goal" className="p-6 sm:p-8">
      <Eyebrow>{first ? "Get started" : "New goal"}</Eyebrow>
      <h2 id="new-goal" className="mt-1 font-display text-2xl text-ink-950">
        What do you want to master?
      </h2>
      {clusters.error ? (
        <ErrorState className="mt-5" error={clusters.error} onRetry={clusters.reload} title="Couldn't load the catalogue" />
      ) : !clusters.data ? (
        <Loading label="Loading tracks" className="mt-5 grid gap-3 md:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-44 rounded-2xl" />
          ))}
        </Loading>
      ) : (
        <form onSubmit={create} className="mt-5">
          <fieldset>
            <legend className="sr-only">Track</legend>
            <div className="grid gap-3 md:grid-cols-3">
              {clusters.data.map((cl) => {
                const on = cl.id === clusterId;
                const t = targetConcepts(cl.id);
                const extra = t.length - cl.concepts.length;
                return (
                  <label
                    key={cl.id}
                    className={cx(
                      "relative flex cursor-pointer flex-col rounded-2xl border p-4 transition-[border-color,box-shadow,background-color] duration-150",
                      on ? "border-signal-500 bg-signal-50/50 shadow-[0_0_0_3px_rgb(110_91_245/0.15)]" : "border-ink-200 hover:border-ink-300 hover:bg-ink-50/50",
                      "has-[input:focus-visible]:outline-2 has-[input:focus-visible]:outline-offset-2 has-[input:focus-visible]:outline-signal-500"
                    )}
                  >
                    <input type="radio" name="cluster" className="sr-only" checked={on} onChange={() => setClusterId(cl.id)} />
                    <span className="flex items-start justify-between gap-2">
                      <span className="font-display text-lg text-ink-950">{cl.name}</span>
                      <span
                        aria-hidden="true"
                        className={cx("grid size-5 shrink-0 place-items-center rounded-full border", on ? "border-signal-600 bg-signal-600 text-white" : "border-ink-300")}
                      >
                        {on && <I.Check className="size-3" />}
                      </span>
                    </span>
                    <span className="mt-1 text-[12px] text-ink-500">
                      {plural(cl.concepts.length, "concept")}
                      {extra > 0 ? ` + ${plural(extra, "prerequisite")}` : ""}
                    </span>
                    <span className="mt-3 rounded-xl bg-ink-950 p-2.5">
                      <MiniMap ids={t} dark label={`${cl.name} concept graph`} className="h-12 w-full" />
                    </span>
                    <span className="mt-3 text-[12px] leading-relaxed text-ink-600">{cl.concepts.map((c) => c.name).join(" · ")}</span>
                  </label>
                );
              })}
            </div>
          </fieldset>
          <div className="mt-6 grid gap-4 sm:grid-cols-[auto_auto_1fr] sm:items-end">
            <label className="block">
              <span className="text-[13px] font-medium text-ink-700">Deadline</span>
              <input type="date" min={today} className={cx(INPUT, "mt-2 h-11")} value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            </label>
            <label className="block">
              <span className="text-[13px] font-medium text-ink-700">Hours per week</span>
              <input
                type="number"
                min="0.5"
                max="80"
                step="0.5"
                inputMode="decimal"
                className={cx(INPUT, "mt-2 h-11 sm:w-32")}
                value={weekly}
                onChange={(e) => setWeekly(e.target.value)}
              />
            </label>
            <p className="text-[13px] leading-relaxed text-ink-500 sm:pb-2.5">
              {clusterId && deadline && Number(weekly) > 0 ? (
                <>
                  At most {plural(targets.length, "module")} (≈ {hours(targets.length * HOURS_PER_ITEM)}) before the diagnostic removes what you already know.
                  You'd have ≈ {hours(available)} by the deadline.
                </>
              ) : (
                "Choose a deadline and weekly hours to see the estimate."
              )}
            </p>
          </div>
          <fieldset className="mt-6 grid gap-4 sm:grid-cols-[auto_1fr_1fr]">
            <legend className="mb-2 text-[13px] font-medium text-ink-700">
              About you <span className="font-normal text-ink-500">(optional, used to personalise your path and questions)</span>
            </legend>
            <label className="block">
              <span className="text-[13px] font-medium text-ink-700">Level</span>
              <select className={cx(INPUT, "mt-2 h-11 sm:w-40")} value={level} onChange={(e) => setLevel(e.target.value)}>
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
              </select>
            </label>
            <label className="block">
              <span className="text-[13px] font-medium text-ink-700">Background</span>
              <input
                className={cx(INPUT, "mt-2 h-11")}
                maxLength={300}
                placeholder="e.g. two years of Python, new to JavaScript"
                value={background}
                onChange={(e) => setBackground(e.target.value)}
              />
            </label>
            <label className="block">
              <span className="text-[13px] font-medium text-ink-700">What you want to build</span>
              <input
                className={cx(INPUT, "mt-2 h-11")}
                maxLength={300}
                placeholder="e.g. a full-stack todo app"
                value={aims}
                onChange={(e) => setAims(e.target.value)}
              />
            </label>
          </fieldset>
          {error && (
            <div className="mt-5">
              <InlineError error={error} />
            </div>
          )}
          <div className="mt-6 flex flex-wrap items-center gap-4">
            <Button type="submit" size="lg" loading={busy} disabled={!valid} iconRight={I.ArrowRight}>
              {busy ? "Preparing diagnostic…" : "Start diagnostic"}
            </Button>
            <p className="text-[12px] text-ink-500">{targets.length ? `${targets.length} questions, one per concept. Takes a few minutes.` : ""}</p>
          </div>
        </form>
      )}
    </Panel>
  );
}

export function Goals({ goals, onOpen, onCreated }) {
  useDocumentTitle("Goals · AdaptiveAI");
  const started = (goals ?? []).filter((g) => g.diagnostic_done);
  const unfinished = (goals ?? []).filter((g) => !g.diagnostic_done);
  return (
    <div className="animate-rise space-y-8">
      <header>
        <Eyebrow>Goals</Eyebrow>
        <h1 className="mt-1 font-display text-3xl tracking-tight text-ink-950 sm:text-[2.6rem]">{started.length ? "Your learning goals" : "Set your first goal"}</h1>
        <p className="mt-2 max-w-2xl text-[14px] text-ink-500">Each goal has its own knowledge map, pace and refreshers. Open one to continue.</p>
      </header>
      {goals === null ? (
        <Loading label="Loading goals" className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1].map((i) => (
            <Skeleton key={i} className="h-60 rounded-2xl" />
          ))}
        </Loading>
      ) : started.length ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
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
        <p className="flex items-start gap-2 text-[12px] leading-relaxed text-ink-500">
          <I.Info className="mt-0.5 size-4 shrink-0" />
          {plural(unfinished.length, "goal")} ({unfinished.map((g) => g.cluster_name).join(", ")}) never finished the diagnostic. Diagnostic questions are only
          available when a goal is created, so start a new goal instead.
        </p>
      )}
      <NewGoal onCreated={onCreated} first={!started.length} />
    </div>
  );
}
