// Roadmap (M3): a free-text goal's weekly plan, built by the Curriculum Architect and validated on the server.
// Weeks are rows; each topic shows its hours, core/optional/project chips and subtopics. Learning on it arrives later.
import { api } from "../api.js";
import { fmtDate, hours, plural } from "../lib/format.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { nodeChips, roadmapSummary, sourceLabel, weekRows, weekSpan } from "../lib/roadmap.js";
import * as I from "../ui/icons.jsx";
import { Button, Callout, Card, Chip, ErrorState, Heading, Kicker, Loading, Skeleton, StatRows } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";

function TopicCard({ node, continued = false }) {
  if (continued)
    return (
      <div className="flex items-center gap-2 rounded-tile border-[1.5px] border-dashed border-line px-4 py-3 text-sm text-ink-faint">
        <I.ArrowRight className="size-4" />
        <span className="font-semibold text-ink-soft">{node.title}</span>
        <span>continues · {weekSpan(node)}</span>
      </div>
    );
  return (
    <Card tone={node.kind === "project" ? "butter" : "surface"} radius="tile" pad="sm" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <Heading as="h3" size="xs" className="min-w-0">
          {node.title}
        </Heading>
        <span className="flex flex-wrap gap-1.5">
          {nodeChips(node).map((c) => (
            <Chip key={c.label} tone={c.tone} size="sm">
              {c.label}
            </Chip>
          ))}
        </span>
      </div>
      {node.summary && <p className="m-0 text-sm text-ink-soft">{node.summary}</p>}
      {node.subtopics.length > 0 && <p className="m-0 text-[13px] text-ink-faint">{node.subtopics.join(" · ")}</p>}
      <p className="m-0 flex flex-wrap items-center gap-3 text-[13px] font-semibold text-ink-faint">
        <span className="inline-flex items-center gap-1">
          <I.Clock className="size-3.5" /> {hours(node.est_hours)}
        </span>
        <span className="inline-flex items-center gap-1">
          <I.Calendar className="size-3.5" /> {weekSpan(node)}
        </span>
      </p>
    </Card>
  );
}

function WeekRow({ row, weekly }) {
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
          <TopicCard key={n.key} node={n} />
        ))}
        {row.continues.map((n) => (
          <TopicCard key={n.key} node={n} continued />
        ))}
      </div>
    </li>
  );
}

export default function Roadmap({ goalId, onBack }) {
  const { data, error, reload } = useLoad(() => api.curriculum(goalId), [goalId]);
  useDocumentTitle(`${data?.role ?? "Roadmap"} · AdaptiveAI`);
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
  const s = roadmapSummary(data);
  const goal = data.goal;
  return (
    <Page width="medium" gap="gap-6">
      <header className="flex flex-col gap-3 px-1 pt-2">
        <div>
          <Button variant="ghost" size="sm" icon={I.ArrowLeft} onClick={onBack}>
            Goals
          </Button>
        </div>
        <Kicker>Roadmap</Kicker>
        <Heading as="h1" size="xl">
          {data.role}
        </Heading>
        {goal.goal_text && <p className="m-0 text-[15px] font-medium text-ink-muted">“{goal.goal_text}”</p>}
        <div className="flex flex-wrap gap-2">
          <Chip tone={data.source.startsWith("template:") ? "outline" : "accent"}>{sourceLabel(data.source)}</Chip>
          <Chip tone={data.fits ? "mastery" : "detourSoft"} icon={data.fits ? I.Check : I.Alert}>
            {data.fits ? "Fits your time" : "Doesn't fully fit"}
          </Chip>
        </div>
      </header>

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
          ]}
        />
        {data.rationale && <p className="m-0 text-sm text-ink-soft">{data.rationale}</p>}
      </Card>

      <Callout icon={I.Info}>
        Lessons and tests for free-text roadmaps are coming next. The MERN tracks are fully playable today.
      </Callout>

      <ol className="m-0 flex list-none flex-col gap-6 p-0" aria-label="Weekly roadmap">
        {weekRows(data).map((row) => (
          <WeekRow key={row.week} row={row} weekly={goal.weekly_hours} />
        ))}
      </ol>
    </Page>
  );
}
