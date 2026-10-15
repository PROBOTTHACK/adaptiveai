// Lesson workspace: outline rail, focused reading column, context rail (where this concept fits, why you're here, video).
import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { ACTIONABLE, buildModel, clusterName, conceptName, prereqs, unlocks } from "../lib/graph.js";
import { hours } from "../lib/format.js";
import { useCopy, useDocumentTitle, useLoad, useTimedLoad } from "../lib/hooks.js";
import { MIN_CONCEPT_SCORE, PASS_OVERALL, TEST_SIZE } from "../lib/rules.js";
import * as I from "../ui/icons.jsx";
import { FocusShell } from "../ui/Shell.jsx";
import { Button, ErrorState, Eyebrow, InlineError, Loading, Panel, Pill, STATE, STATE_DOT, Skeleton, StatePill, cx, focusRing } from "../ui/kit.jsx";

const SECTIONS = [
  ["overview", "Overview"],
  ["key-points", "Key points"],
  ["examples", "Worked examples"],
  ["practice", "Practice"],
  ["assessment", "Assessment"],
];

function useScrollSpy(ids, ready) {
  const [active, setActive] = useState(ids[0]);
  useEffect(() => {
    if (!ready) return;
    const io = new IntersectionObserver(
      (entries) => {
        const vis = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (vis[0]) setActive(vis[0].target.id);
      },
      { rootMargin: "-15% 0px -70% 0px" }
    );
    ids.forEach((id) => {
      const el = document.getElementById(id);
      if (el) io.observe(el);
    });
    return () => io.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);
  return active;
}

function Outline({ active }) {
  return (
    <>
      <nav aria-label="Lesson outline" className="hidden lg:block">
        <div className="sticky top-24">
          <Eyebrow>In this module</Eyebrow>
          <ol className="mt-3 space-y-0.5 border-l border-ink-200">
            {SECTIONS.map(([id, label]) => (
              <li key={id}>
                <a
                  href={`#${id}`}
                  aria-current={active === id ? "location" : undefined}
                  className={cx(
                    "-ml-px block border-l-2 py-1.5 pl-4 text-[13px] transition-colors duration-150",
                    active === id ? "border-signal-600 font-medium text-ink-900" : "border-transparent text-ink-500 hover:border-ink-300 hover:text-ink-800",
                    focusRing
                  )}
                >
                  {label}
                </a>
              </li>
            ))}
          </ol>
        </div>
      </nav>
      <nav aria-label="Lesson outline" className="-mx-4 overflow-x-auto px-4 lg:hidden">
        <ol className="flex gap-2">
          {SECTIONS.map(([id, label]) => (
            <li key={id}>
              <a
                href={`#${id}`}
                className={cx(
                  "block whitespace-nowrap rounded-full px-3 py-1.5 text-[12px] font-medium ring-1 ring-inset",
                  active === id ? "bg-ink-900 text-white ring-ink-900" : "bg-white text-ink-600 ring-ink-200",
                  focusRing
                )}
              >
                {label}
              </a>
            </li>
          ))}
        </ol>
      </nav>
    </>
  );
}

function blockedReason(item) {
  if (ACTIONABLE.includes(item.status)) return null;
  if (item.status === "passed") return "You've already passed this module.";
  if (item.status === "paused") return "This module is paused until its refresher is passed.";
  return "This module is still locked.";
}

function StartCard({ item, starting, error, onStart, compact = false }) {
  const blocked = blockedReason(item);
  return (
    <div className={cx(!compact && "rounded-2xl bg-ink-950 p-5 text-white shadow-stage")}>
      {!compact && (
        <>
          <Eyebrow className="text-signal-300">Assessment</Eyebrow>
          <p className="mt-2 text-[14px] leading-relaxed text-ink-200">
            Up to {TEST_SIZE} questions · pass at {PASS_OVERALL * 100}% overall with no concept under {MIN_CONCEPT_SCORE * 100}%.
          </p>
        </>
      )}
      <Button
        className={cx(!compact && "mt-4 w-full")}
        size={compact ? "md" : "lg"}
        variant={compact ? "primary" : item.kind === "branch" ? "detour" : "light"}
        iconRight={I.ArrowRight}
        loading={starting}
        disabled={!!blocked}
        onClick={onStart}
      >
        {starting ? "Preparing questions…" : "Take assessment"}
      </Button>
      {blocked && <p className={cx("mt-2 text-[12px]", compact ? "text-ink-500" : "text-ink-300")}>{blocked}</p>}
      {error && (
        <div className="mt-3">
          <InlineError error={error} />
        </div>
      )}
    </div>
  );
}

function WhereItFits({ model, conceptId }) {
  if (!model) return <Skeleton className="h-48 rounded-2xl" />;
  const reqs = prereqs(conceptId).filter((p) => model.nodes[p]);
  const next = unlocks(conceptId, model.targets);
  const row = (id, here = false) => {
    const n = model.nodes[id];
    return (
      <li
        key={id}
        className={cx(
          "flex items-center gap-2.5 rounded-xl px-3 py-2 text-[13px]",
          here ? "bg-signal-50 font-semibold text-signal-800 ring-1 ring-inset ring-signal-200" : "text-ink-700"
        )}
      >
        <span aria-hidden="true" className={cx("size-2 shrink-0 rounded-full", STATE_DOT[n.state])} />
        <span className="min-w-0 flex-1 truncate">{n.name}</span>
        <span className="text-[11px] font-normal text-ink-500">{here ? "this module" : STATE[n.state].label}</span>
      </li>
    );
  };
  return (
    <Panel className="p-5">
      <Eyebrow>Where this fits</Eyebrow>
      <p className="mt-3 text-[11px] font-medium uppercase tracking-wider text-ink-400">Builds on</p>
      <ul className="mt-1">{reqs.length ? reqs.map((id) => row(id)) : <li className="px-3 py-2 text-[13px] text-ink-400">No prerequisites</li>}</ul>
      <div aria-hidden="true" className="ml-[17px] h-3 w-px bg-ink-200" />
      <ul>{row(conceptId, true)}</ul>
      <div aria-hidden="true" className="ml-[17px] h-3 w-px bg-ink-200" />
      <p className="text-[11px] font-medium uppercase tracking-wider text-ink-400">Unlocks</p>
      <ul className="mt-1">{next.length ? next.map((id) => row(id)) : <li className="px-3 py-2 text-[13px] text-ink-400">The end of this goal</li>}</ul>
    </Panel>
  );
}

function WorkspaceSkeleton({ slow }) {
  return (
    <Loading label={slow ? "Still generating your lesson" : "Preparing your lesson"} className="grid gap-10 lg:grid-cols-[200px_minmax(0,1fr)] xl:grid-cols-[200px_minmax(0,1fr)_300px]">
      <div className="hidden space-y-3 lg:block">
        {SECTIONS.map(([id]) => (
          <Skeleton key={id} className="h-4 w-32" />
        ))}
      </div>
      <div className="space-y-4">
        <Skeleton className="h-3 w-40" />
        <Skeleton className="h-12 w-3/4" />
        {slow ? (
          <p className="flex items-center gap-2 pt-2 text-[14px] font-medium text-ink-700">
            <I.Spark className="size-4 shrink-0 text-signal-600" />
            Still generating your lesson… A new lesson can take up to a minute and a half; it opens instantly next time.
          </p>
        ) : (
          <p className="pt-2 text-[13px] text-ink-500">Preparing your lesson. A freshly generated lesson can take a moment.</p>
        )}
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className={cx("h-4", i % 3 === 2 ? "w-2/3" : "w-full")} />
        ))}
      </div>
      <Skeleton className="hidden h-64 rounded-2xl xl:block" />
    </Loading>
  );
}

export default function Workspace({ goalId, itemId, onExit, onStart }) {
  const mod = useTimedLoad((signal) => api.module(itemId, { signal }), [itemId]);
  const ctx = useLoad(() => api.path(goalId), [goalId]);
  const model = useMemo(() => (ctx.data ? buildModel(ctx.data) : null), [ctx.data]);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState(null);
  const [copied, copy] = useCopy();
  const active = useScrollSpy(
    SECTIONS.map((s) => s[0]),
    !!mod.data
  );
  const item = mod.data?.item;
  const refresherFor = (model && item && model.itemById[item.id]?.lane?.parentItem) || null;
  useDocumentTitle(item ? `${item.title} · AdaptiveAI` : "Lesson · AdaptiveAI");

  async function start() {
    setStarting(true);
    setStartError(null);
    try {
      const attempt = await api.startTest(itemId);
      onStart(attempt, { title: item.title, conceptId: item.concept_id, kind: item.kind, depth: item.depth, refresherFor: refresherFor?.title ?? null });
    } catch (e) {
      setStartError(e);
      setStarting(false);
    }
  }

  const crumbs = [ctx.data?.goal.cluster_name ?? "Goal", item ? (item.kind === "branch" ? "Refresher" : `Module ${item.position + 1}`) : "Lesson", item?.title ?? "…"];
  const served = mod.data?.served_by;

  return (
    <FocusShell
      crumbs={crumbs}
      onExit={onExit}
      right={
        served && (
          <Pill tone={served === "mock" || served === "template" ? "ink" : "signal"} icon={I.Spark}>
            {served === "mock" || served === "template" ? "Template lesson" : `Generated · ${served}`}
          </Pill>
        )
      }
    >
      {mod.error ? (
        <ErrorState error={mod.error} onRetry={mod.reload} title="Couldn't open this lesson" />
      ) : !mod.data ? (
        <WorkspaceSkeleton slow={mod.slow} />
      ) : (
        (() => {
          const { lesson, video_url } = mod.data;
          const paras = lesson.summary.split(/\n{2,}/).filter(Boolean);
          return (
            <div className="grid gap-8 pb-24 lg:grid-cols-[200px_minmax(0,1fr)] lg:gap-10 lg:pb-0 xl:grid-cols-[200px_minmax(0,1fr)_300px]">
              <Outline active={active} />
              <article className="min-w-0 max-w-[70ch] animate-rise">
                <section id="overview" aria-labelledby="h-overview" className="scroll-mt-24">
                  <Eyebrow className={refresherFor ? "text-detour-700" : "text-signal-700"}>
                    {item.kind === "branch" ? `Refresher · depth ${item.depth}` : `Module ${item.position + 1}`} · {clusterName(item.concept_id)}
                  </Eyebrow>
                  <h1 id="h-overview" className="mt-3 font-display text-[2.3rem] leading-[1.1] tracking-tight text-ink-950 sm:text-5xl">
                    {lesson.title}
                  </h1>
                  <div className="mt-5 flex flex-wrap items-center gap-2">
                    <StatePill state={item.status} />
                    <Pill icon={I.Book}>{conceptName(item.concept_id)}</Pill>
                    {model?.perItemHours != null && <Pill icon={I.Clock}>≈ {hours(model.perItemHours)} effort</Pill>}
                  </div>
                  {refresherFor && (
                    <div className="mt-7 flex gap-4 rounded-2xl border border-detour-200 bg-[linear-gradient(100deg,var(--color-detour-50),#fff)] p-5">
                      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-detour-400 text-ink-950">
                        <I.Branch className="size-5" />
                      </span>
                      <div>
                        <p className="font-semibold text-ink-900">Why you're here</p>
                        <p className="mt-1 text-[14px] leading-relaxed text-ink-600">
                          Your assessment for “{refresherFor.title}” showed a gap in {conceptName(item.concept_id)}. Pass this refresher and
                          “{refresherFor.title}” resumes exactly where you left it.
                        </p>
                      </div>
                    </div>
                  )}
                  <div className="mt-8 space-y-5 text-[17px] leading-8 text-ink-700">
                    {paras.map((p, i) => (
                      <p key={i}>{p}</p>
                    ))}
                  </div>
                </section>

                <section id="key-points" aria-labelledby="h-key" className="mt-14 scroll-mt-24">
                  <h2 id="h-key" className="font-display text-2xl text-ink-900">
                    Key points
                  </h2>
                  <ol className="mt-5 grid gap-3">
                    {lesson.key_points.map((k, i) => (
                      <li key={i} className="flex gap-4 rounded-2xl border border-ink-200/80 bg-white p-4 shadow-panel">
                        <span aria-hidden="true" className="font-display text-2xl leading-none tabular-nums text-signal-500">
                          {String(i + 1).padStart(2, "0")}
                        </span>
                        <span className="pt-0.5 text-[15px] leading-relaxed text-ink-800">{k}</span>
                      </li>
                    ))}
                  </ol>
                </section>

                <section id="examples" aria-labelledby="h-examples" className="mt-14 scroll-mt-24">
                  <h2 id="h-examples" className="font-display text-2xl text-ink-900">
                    Worked examples
                  </h2>
                  <span className="sr-only" aria-live="polite">
                    {copied && copied !== "error" ? "Code copied to clipboard" : copied === "error" ? "Copy failed" : ""}
                  </span>
                  <div className="mt-5 space-y-8">
                    {lesson.snippets.map((s, i) => {
                      const key = `snippet-${i}`;
                      return (
                        <div key={key}>
                          <figure className="overflow-hidden rounded-2xl bg-ink-950 shadow-lift ring-1 ring-ink-900">
                            <div className="flex items-center justify-between gap-3 border-b border-white/10 px-4 py-2.5">
                              <figcaption className="min-w-0 truncate">
                                <span className="font-mono text-[11px] uppercase tracking-wider text-signal-300">{s.language}</span>
                                <span className="ml-3 text-[13px] text-ink-200">{s.title}</span>
                              </figcaption>
                              <Button size="sm" variant="glass" icon={copied === key ? I.Check : I.Copy} onClick={() => copy(s.code, key)}>
                                {copied === key ? "Copied" : "Copy"}
                              </Button>
                            </div>
                            <pre className="overflow-x-auto p-4 font-mono text-[13px] leading-6 text-ink-100">
                              <code>{s.code}</code>
                            </pre>
                          </figure>
                          <p className="mt-3 text-[15px] leading-relaxed text-ink-600">{s.explanation}</p>
                        </div>
                      );
                    })}
                  </div>
                </section>

                <section id="practice" aria-labelledby="h-practice" className="mt-14 scroll-mt-24">
                  <h2 id="h-practice" className="font-display text-2xl text-ink-900">
                    {lesson.practice.title}
                  </h2>
                  <p className="mt-2 text-[15px] leading-relaxed text-ink-600">{lesson.practice.description}</p>
                  <ol className="mt-6">
                    {lesson.practice.steps.map((s, i, all) => (
                      <li key={i} className="relative flex gap-4 pb-5 last:pb-0">
                        {i < all.length - 1 && <span aria-hidden="true" className="absolute bottom-0 left-4 top-8 w-px bg-ink-200" />}
                        <span className="relative grid size-8 shrink-0 place-items-center rounded-full bg-white font-mono text-[12px] text-ink-700 ring-1 ring-ink-200">
                          {i + 1}
                        </span>
                        <p className="pt-1 text-[15px] leading-relaxed text-ink-800">{s}</p>
                      </li>
                    ))}
                  </ol>
                </section>

                <section id="assessment" aria-labelledby="h-assess" className="mt-14 scroll-mt-24">
                  <Panel className="overflow-hidden">
                    <div className="grid items-center gap-6 bg-[radial-gradient(120%_140%_at_100%_0%,var(--color-signal-50),#fff_60%)] p-6 sm:grid-cols-[1fr_auto] sm:p-8">
                      <div>
                        <Eyebrow className="text-signal-700">Assessment</Eyebrow>
                        <h2 id="h-assess" className="mt-1 font-display text-2xl text-ink-900">
                          Ready to check your understanding?
                        </h2>
                        <ul className="mt-4 space-y-2 text-[14px] text-ink-600">
                          <li className="flex gap-2">
                            <I.Check className="mt-0.5 size-4 shrink-0 text-mastery-600" />
                            Up to {TEST_SIZE} questions on {conceptName(item.concept_id)} and its prerequisites
                          </li>
                          <li className="flex gap-2">
                            <I.Check className="mt-0.5 size-4 shrink-0 text-mastery-600" />
                            Pass with {PASS_OVERALL * 100}% overall and no concept under {MIN_CONCEPT_SCORE * 100}%
                          </li>
                          <li className="flex gap-2">
                            <I.Branch className="mt-0.5 size-4 shrink-0 text-detour-600" />A weak prerequisite opens a short refresher; this module waits for you
                          </li>
                        </ul>
                      </div>
                      <StartCard compact item={item} starting={starting} error={startError} onStart={start} />
                    </div>
                  </Panel>
                </section>
              </article>

              <aside aria-label="Module context" className="space-y-5 lg:col-start-2 xl:sticky xl:top-24 xl:col-start-auto xl:self-start">
                <div className="hidden xl:block">
                  <StartCard item={item} starting={starting} error={startError} onStart={start} />
                </div>
                {!ctx.error && <WhereItFits model={model} conceptId={item.concept_id} />}
                <Panel className="p-5">
                  <Eyebrow>Watch</Eyebrow>
                  <p className="mt-2 text-[13px] leading-relaxed text-ink-600">Prefer video? Search YouTube for a short {conceptName(item.concept_id)} tutorial.</p>
                  <Button as="a" href={video_url} target="_blank" rel="noreferrer" className="mt-3 w-full" variant="secondary" icon={I.Video} iconRight={I.External}>
                    Find a tutorial
                  </Button>
                </Panel>
              </aside>

              <div className="fixed inset-x-0 bottom-0 z-20 border-t border-ink-200 bg-paper/90 px-4 py-3 backdrop-blur-md lg:hidden">
                <div className="flex items-center justify-between gap-3">
                  <p className="min-w-0 truncate text-[12px] text-ink-500">
                    Up to {TEST_SIZE} questions · pass at {PASS_OVERALL * 100}%
                  </p>
                  <Button iconRight={I.ArrowRight} loading={starting} disabled={!!blockedReason(item)} onClick={start}>
                    Take assessment
                  </Button>
                </div>
              </div>
            </div>
          );
        })()
      )}
    </FocusShell>
  );
}
