// Roadmap: a free-text goal's weekly plan, built by the Curriculum Architect in a background job (M4) and validated
// on the server. While it builds: a live checklist (polls GET /jobs/{id}); if it failed: the reason and "Try again".
// Weeks are rows; each topic shows its hours, core/optional/project chips and subtopics. Learning on it arrives later.
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { fmtDate, hours, plural } from "../lib/format.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { JobFailedError, jobRatio, pollJob, stageList } from "../lib/jobs.js";
import { itemKind } from "../lib/branches.js";
import { actionLabel, engagementText, heat, paceBadge, paceLine, replanText } from "../lib/monitor.js";
import { isOpenable, progressLabel, statusChip } from "../lib/nodes.js";
import { evidenceLabel, nodeChips, roadmapSummary, safeUrl, sourceLabel, sourcesLabel, weekRows, weekSpan } from "../lib/roadmap.js";
import * as I from "../ui/icons.jsx";
import {
  Button,
  Callout,
  Card,
  Chip,
  ErrorState,
  Heading,
  InlineError,
  Kicker,
  Loading,
  Meter,
  Skeleton,
  StatRows,
} from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";
import { IntentBox } from "../ui/IntentBox.jsx";
import { WhyLink } from "../ui/WhyDrawer.jsx";

/** Detour lane under a paused topic (M8a): the refreshers it waits on. */
function DetourLane({ items, onOpenItem }) {
  if (!items?.length) return null;
  return (
    <ul className="m-0 ml-3 flex list-none flex-col gap-1.5 border-l-2 border-dashed border-detour pl-3" aria-label="Refreshers">
      {items.map((it) => (
        <li key={it.id}>
          <button
            type="button"
            onClick={() => onOpenItem?.(it.id)}
            className="flex w-full cursor-pointer items-center gap-2 rounded-[12px] bg-detour-pill px-3 py-2 text-left text-sm text-detour-text hover:brightness-95"
          >
            <I.Flag className="size-4 shrink-0" />
            <span className="font-semibold">{it.title}</span>
            <span className="ml-auto text-xs">{itemKind(it)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** "Re-plan available" (M8b): a roadmap v2 that fits the time left. Never applied without the learner's OK. */
function ReplanCard({ goalId, offer, onDone }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const act = (name, fn) => async () => {
    setBusy(name);
    setError(null);
    try {
      await fn();
      onDone();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };
  return (
    <Callout tone="detour" icon={I.Calendar} title="Re-plan available">
      <p className="m-0 mt-1">{replanText(offer)}</p>
      {offer.rationale && <p className="m-0 mt-1 text-sm">Why: {offer.rationale}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        <WhyLink goalId={goalId} title="Why a re-plan?" label="Why? (history)" />
        <Button size="sm" icon={I.Check} loading={busy === "accept"} disabled={Boolean(busy)} onClick={act("accept", () => api.acceptReplan(goalId, offer.decision_id))}>
          Use the new plan
        </Button>
        <Button size="sm" variant="outline" loading={busy === "dismiss"} disabled={Boolean(busy)} onClick={act("dismiss", () => api.dismissReplan(goalId, offer.decision_id))}>
          Not now
        </Button>
      </div>
      <InlineError error={error} />
    </Callout>
  );
}

/** Learner Monitor (M8b): pace, engagement, the coach's note, the hardest topics; the re-plan offer. */
export function MonitorPanel({ goalId, version, onChanged }) {
  const { data, error, loading, reload } = useLoad(() => api.monitor(goalId), [goalId, version]);
  if (error)
    return (
      <div className="flex flex-wrap items-center gap-3 rounded-panel border-[1.5px] border-dashed border-line bg-white/60 px-5 py-4" role="status">
        <I.Info className="size-5 shrink-0 text-ink-faint" />
        <p className="m-0 flex-1 text-sm text-ink-soft">Your pace isn't available right now. Your roadmap and topics still work.</p>
        <Button size="sm" variant="outline" icon={I.Refresh} loading={loading} onClick={reload}>
          Try again
        </Button>
      </div>
    );
  if (!data) return <Skeleton className="h-28 w-full" />;
  const badge = paceBadge(data.pace);
  const hard = data.struggle.filter((s) => s.score >= 0.3).slice(0, 3);
  return (
    <div className="flex flex-col gap-4">
      <Card pad="md" className="flex flex-col gap-3" aria-label="Your pace">
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone={badge.tone}>{badge.label}</Chip>
          <span className="text-sm font-semibold text-ink-soft">{paceLine(data.pace)}</span>
          <span className="text-sm text-ink-faint">· {engagementText(data.engagement)}</span>
        </div>
        <p className="m-0 text-ink">{data.coach.note}</p>
        {actionLabel(data.coach.action) && <p className="m-0 text-sm text-ink-faint">{actionLabel(data.coach.action)}</p>}
        {hard.length > 0 && (
          <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0" aria-label="Hardest topics">
            {hard.map((s) => {
              const h = heat(s.score);
              return (
                <li key={s.key}>
                  <Chip tone={h.tone} size="sm">
                    {s.title} · {h.label}
                  </Chip>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
      {data.replan && (
        <ReplanCard
          goalId={goalId}
          offer={data.replan}
          onDone={() => {
            reload();
            onChanged();
          }}
        />
      )}
    </div>
  );
}

function TopicCard({ node, goalId, continued = false, onOpen, onOpenItem }) {
  if (continued)
    return (
      <div className="flex items-center gap-2 rounded-tile border-[1.5px] border-dashed border-line px-4 py-3 text-sm text-ink-faint">
        <I.ArrowRight className="size-4" />
        <span className="font-semibold text-ink-soft">{node.title}</span>
        <span>continues · {weekSpan(node)}</span>
      </div>
    );
  const status = statusChip(node.status);
  const openable = onOpen && isOpenable(node);
  return (
    <Card tone={node.kind === "project" ? "butter" : "surface"} radius="tile" pad="sm" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <Heading as="h3" size="xs" className="min-w-0">
          {openable ? (
            <button type="button" onClick={() => onOpen(node.id)} className="cursor-pointer text-left underline-offset-2 hover:underline">
              {node.title}
            </button>
          ) : (
            node.title
          )}
        </Heading>
        <span className="flex flex-wrap gap-1.5">
          {status && (
            <Chip tone={status.tone} size="sm" icon={node.status === "locked" ? I.Lock : undefined}>
              {status.label}
            </Chip>
          )}
          {nodeChips(node).map((c) => (
            <Chip key={c.label} tone={c.tone} size="sm">
              {c.label}
            </Chip>
          ))}
        </span>
      </div>
      {node.summary && <p className="m-0 text-sm text-ink-soft">{node.summary}</p>}
      <DetourLane items={node.paused_on} onOpenItem={onOpenItem} />
      {node.paused_on?.length > 0 && <WhyLink goalId={goalId} nodeId={node.id} title={`Why is ${node.title} paused?`} className="self-start" />}
      {node.subtopics.length > 0 && <p className="m-0 text-[13px] text-ink-faint">{node.subtopics.join(" · ")}</p>}
      <p className="m-0 flex flex-wrap items-center gap-3 text-[13px] font-semibold text-ink-faint">
        <span className="inline-flex items-center gap-1">
          <I.Clock className="size-3.5" /> {hours(node.est_hours)}
        </span>
        <span className="inline-flex items-center gap-1">
          <I.Calendar className="size-3.5" /> {weekSpan(node)}
        </span>
        {evidenceLabel(node) && (
          <span className="inline-flex items-center gap-1" title="How many of the sources mention this topic">
            <I.Book className="size-3.5" /> {evidenceLabel(node)}
          </span>
        )}
      </p>
    </Card>
  );
}

function Sources({ curriculum }) {
  const label = sourcesLabel(curriculum);
  if (!label) return null;
  return (
    <Card pad="md" className="flex flex-col gap-3">
      <Heading as="h2" size="xs">
        {label}
      </Heading>
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0 text-sm">
        {curriculum.sources.map((s) => (
          <li key={s.url} className="flex items-start gap-2">
            <I.External className="mt-0.5 size-3.5 shrink-0 text-ink-faint" />
            {curriculum.evidence_kind === "web" && safeUrl(s.url) ? (
              <a href={safeUrl(s.url)} target="_blank" rel="noopener noreferrer" className="font-semibold text-ink underline-offset-2 hover:underline">
                {s.title}
              </a>
            ) : (
              <span className="text-ink-soft">{s.title}</span>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function WeekRow({ row, weekly, goalId, onOpen, onOpenItem }) {
  return (
    <li className="grid gap-3 md:grid-cols-[140px_1fr]">
      <div className="flex items-baseline gap-2 md:flex-col md:gap-0.5">
        <Kicker as="h2" tone="ink">
          Week {row.week}
        </Kicker>
        <span className="text-[13px] font-semibold text-ink-faint">
          {hours(row.hours)} of {hours(weekly)}
        </span>
      </div>
      <div className="flex flex-col gap-2">
        {row.starts.map((n) => (
          <TopicCard key={n.key} node={n} goalId={goalId} onOpen={onOpen} onOpenItem={onOpenItem} />
        ))}
        {row.continues.map((n) => (
          <TopicCard key={n.key} node={n} continued />
        ))}
      </div>
    </li>
  );
}

function Header({ goal, title, onBack, backLabel = "Goals", children }) {
  return (
    <header className="flex flex-col gap-3 px-1 pt-2">
      <div>
        <Button variant="ghost" size="sm" icon={I.ArrowLeft} onClick={onBack}>
          {backLabel}
        </Button>
      </div>
      <Kicker>Roadmap</Kicker>
      <Heading as="h1" size="xl">
        {title}
      </Heading>
      {goal.goal_text && <p className="m-0 text-[15px] font-medium text-ink-muted">“{goal.goal_text}”</p>}
      {children}
    </header>
  );
}

const STAGE_ICON = { done: I.Check, active: I.Hourglass, pending: I.Clock };

/** Live checklist while the build job runs; calls onFinished when it is done or failed (the page then reloads). */
function BuildScreen({ goal, job: initial, onFinished, onBack }) {
  const [job, setJob] = useState(initial);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!initial) return undefined;
    setError(null);
    const { promise, cancel } = pollJob(() => api.job(initial.id), { onProgress: setJob });
    promise.then(onFinished, (e) => (e instanceof JobFailedError ? onFinished() : setError(e)));
    return cancel;
  }, [initial, onFinished, attempt]);
  return (
    <Page width="medium" gap="gap-6">
      <Header goal={goal} title={goal.cluster_name} onBack={onBack} />
      <Card pad="lg" className="flex flex-col gap-5" aria-live="polite">
        <div className="flex flex-col gap-2">
          <Heading as="h2" size="sm">
            Building your roadmap
          </Heading>
          <p className="m-0 text-sm text-ink-faint">{job?.progress?.message || "Waiting to start"}…</p>
          <Meter value={jobRatio(job)} label="Roadmap build progress" />
        </div>
        <ol className="m-0 flex list-none flex-col gap-3 p-0">
          {stageList(job).map((st) => {
            const Icon = STAGE_ICON[st.state];
            return (
              <li key={st.key} className="flex items-center gap-3">
                <Icon className={st.state === "done" ? "size-5 text-mastery-deep" : st.state === "active" ? "size-5 text-accent" : "size-5 text-ink-ghost"} />
                <span className={st.state === "pending" ? "text-ink-faint" : "font-semibold text-ink"}>{st.label}</span>
              </li>
            );
          })}
        </ol>
        <p className="m-0 text-sm text-ink-faint">You can leave this page: the build keeps running and your roadmap will be here.</p>
        {error && (
          <div className="flex flex-col gap-3">
            <InlineError error={error} />
            <div>
              <Button variant="outline" size="sm" icon={I.Refresh} onClick={() => setAttempt((n) => n + 1)}>
                Check again
              </Button>
            </div>
          </div>
        )}
      </Card>
    </Page>
  );
}

function FailedBuild({ goal, job, onRetried, onBack }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function retry() {
    setBusy(true);
    setError(null);
    try {
      await api.rebuildCurriculum(goal.id);
      onRetried();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }
  return (
    <Page width="medium" gap="gap-6">
      <Header goal={goal} title={goal.cluster_name} onBack={onBack} />
      <Callout
        tone="detour"
        icon={I.Alert}
        title="We couldn't build this roadmap"
        action={
          <Button variant="detour" size="sm" icon={I.Refresh} loading={busy} onClick={retry}>
            Try again
          </Button>
        }
      >
        <p className="m-0 mt-1">{job?.error || "The build stopped before it finished."}</p>
      </Callout>
      <InlineError error={error} />
    </Page>
  );
}

/** Build progress, then the weekly schedule. `onReady` (optional): open the goal's dashboard once it is built; `onDashboard`
 * (optional): back to that dashboard from the schedule. */
export default function Roadmap({ goalId, onBack, onOpenNode, onOpenItem, onReady, onDashboard }) {
  const { data, error, reload } = useLoad(() => api.curriculum(goalId), [goalId]);
  const [asked, setAsked] = useState(0); // bumped by the intent box so the Monitor panel re-reads (re-plan offer)
  useDocumentTitle(`${data?.role ?? "Roadmap"} · Adaptive AI`);
  if (error)
    return (
      <Page>
        <ErrorState error={error} onRetry={reload} title="Couldn't load this roadmap" />
      </Page>
    );
  if (!data)
    return (
      <Loading label="Loading roadmap">
        <Page>
          <Skeleton className="h-[420px] rounded-hero" />
        </Page>
      </Loading>
    );
  if (data.status === "building")
    return <BuildScreen goal={data.goal} job={data.job} onFinished={onReady ? () => api.curriculum(goalId).then((d) => (d.status === "ready" ? onReady() : reload()), reload) : reload} onBack={onBack} />;
  if (data.status === "failed") return <FailedBuild goal={data.goal} job={data.job} onRetried={reload} onBack={onBack} />;
  const s = roadmapSummary(data);
  const goal = data.goal;
  return (
    <Page width="medium" gap="gap-6">
      <Header goal={goal} title={data.role} onBack={onDashboard ?? onBack} backLabel={onDashboard ? "Dashboard" : "Goals"}>
        <div className="flex flex-wrap gap-2">
          <Chip tone={data.source.startsWith("template:") ? "outline" : "accent"}>{sourceLabel(data.source)}</Chip>
          <Chip tone={data.fits ? "mastery" : "detourSoft"} icon={data.fits ? I.Check : I.Alert}>
            {data.fits ? "Fits your time" : "Doesn't fully fit"}
          </Chip>
        </div>
      </Header>

      {data.warnings.length > 0 && (
        <Callout tone="detour" icon={I.Alert} title={data.fits ? "Heads up" : "Honest estimate"}>
          {data.warnings.map((w) => (
            <p key={w} className="m-0 mt-1">
              {w}
            </p>
          ))}
        </Callout>
      )}

      <Card pad="md" className="flex flex-col gap-4">
        <StatRows
          rows={[
            ["Topics", `${s.topics} (${s.core} core)`],
            ["Planned time", hours(s.hours)],
            ["Schedule", `${plural(s.weeks, "week")} at ${hours(goal.weekly_hours)}/week`],
            ["Deadline", fmtDate(goal.deadline)],
            ...(data.progress ? [["Progress", progressLabel(data.progress)]] : []),
          ]}
        />
        {data.rationale && <p className="m-0 text-sm text-ink-soft">{data.rationale}</p>}
      </Card>

      <Sources curriculum={data} />

      {data.progress && !data.progress.complete && <IntentBox
          goalId={goalId}
          onOpenNode={onOpenNode}
          onChanged={() => {
            setAsked((n) => n + 1);
            reload();
          }}
        />}

      {data.progress && <MonitorPanel goalId={goalId} version={`${data.version}.${asked}`} onChanged={reload} />}

      {data.progress?.complete ? (
        <Callout tone="mastery" icon={I.Award} title="Roadmap complete">
          <p className="m-0 mt-1">Every core topic is passed or skipped.</p>
        </Callout>
      ) : (
        <Callout icon={I.Info}>
          Open a topic that's ready: test out of it if you already know it, or learn it and take the topic test. Passing unlocks what comes next.
        </Callout>
      )}

      {data.reviews?.length > 0 && (
        <Callout tone="detour" icon={I.Flag} title="Quick reviews">
          <p className="m-0 mt-1">You tested out of these topics but missed a review question. A short refresher keeps them fresh.</p>
          <DetourLane items={data.reviews} onOpenItem={onOpenItem} />
        </Callout>
      )}

      <ol className="m-0 flex list-none flex-col gap-6 p-0" aria-label="Weekly roadmap">
        {weekRows(data).map((row) => (
          <WeekRow key={row.week} row={row} weekly={goal.weekly_hours} goalId={goalId} onOpen={onOpenNode} onOpenItem={onOpenItem} />
        ))}
      </ol>
    </Page>
  );
}
