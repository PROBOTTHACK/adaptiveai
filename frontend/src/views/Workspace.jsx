// Lesson: pastel hero, numbered sections with code, key takeaways and the quiz start; side rail with the outline,
// where the concept fits, a video search and the lesson source.
import { useMemo, useState } from "react";
import { api } from "../api.js";
import { ACTIONABLE, buildModel, conceptName, prereqs, unlocks } from "../lib/graph.js";
import { useDocumentTitle, useLoad, useTimedLoad } from "../lib/hooks.js";
import { lessonOutline } from "../lib/lessonView.js";
import { MIN_CONCEPT_SCORE, PASS_OVERALL, TEST_SIZE } from "../lib/rules.js";
import * as I from "../ui/icons.jsx";
import {
  Button,
  Callout,
  Card,
  Chip,
  CodeBlock,
  ConceptRow,
  Dot,
  ErrorState,
  Heading,
  IconDisc,
  InlineError,
  Kicker,
  Loading,
  NumberBadge,
  STATUS,
  Skeleton,
  StatusChip,
  Steps,
  conceptLook,
  cx,
} from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";

const isTemplate = (servedBy) => servedBy === "mock" || servedBy === "template";

function blockedReason(item) {
  if (ACTIONABLE.includes(item.status)) return null;
  if (item.status === "passed") return "You've already passed this module.";
  if (item.status === "paused") return "This module is paused until its refresher is passed.";
  return "This module is still locked.";
}

function LessonSection({ n, section }) {
  return (
    <Card
      as="section"
      id={section.id}
      aria-labelledby={`${section.id}-h`}
      radius="card"
      pad="none"
      className="flex scroll-mt-4 flex-col gap-3 p-[clamp(18px,3vw,28px)]"
    >
      <div className="flex items-center gap-3">
        <NumberBadge n={n} tone="solid" />
        <Heading id={`${section.id}-h`} size="sm">
          {section.title}
        </Heading>
      </div>
      {section.paragraphs.map((p, i) => (
        <p key={i} className="m-0 max-w-[680px] text-pretty text-ink-soft">
          {p}
        </p>
      ))}
      {section.code && <CodeBlock code={section.code.code} caption={section.code.language} />}
      {section.steps && <Steps items={section.steps} />}
    </Card>
  );
}

function WhereItFits({ model, conceptId }) {
  if (!model) return <Skeleton className="h-48 rounded-card" />;
  const row = (id, here = false) => {
    const n = model.nodes[id];
    return <ConceptRow key={id} dot={STATUS[n.state].dot} title={n.name} meta={here ? "this lesson" : STATUS[n.state].label} current={here} />;
  };
  const reqs = prereqs(conceptId).filter((p) => model.nodes[p]);
  const next = unlocks(conceptId, model.targets);
  return (
    <Card radius="card" pad="none" className="flex flex-col gap-2 p-5">
      <Heading as="h2" size="xxs">
        Where this fits
      </Heading>
      <Kicker>Builds on</Kicker>
      {reqs.length ? reqs.map((id) => row(id)) : <p className="m-0 text-sm text-ink-faint">No prerequisites</p>}
      {row(conceptId, true)}
      <Kicker>Unlocks</Kicker>
      {next.length ? next.map((id) => row(id)) : <p className="m-0 text-sm text-ink-faint">The end of this goal</p>}
    </Card>
  );
}

function LessonSkeleton({ slow }) {
  return (
    <Loading label={slow ? "Still generating your lesson" : "Preparing your lesson"}>
      <Page width="lesson">
        <Skeleton className="h-64 rounded-hero" />
        {slow ? (
          <Callout tone="accent" icon={I.Clock}>
            Still generating your lesson… A new lesson can take up to a minute and a half; it opens instantly next time.
          </Callout>
        ) : (
          <p className="m-0 text-sm text-ink-faint">Preparing your lesson. A freshly generated lesson can take a moment.</p>
        )}
        <Skeleton className="h-56 rounded-card" />
        <Skeleton className="h-56 rounded-card" />
      </Page>
    </Loading>
  );
}

export default function Workspace({ goalId, itemId, onExit, onStart }) {
  const mod = useTimedLoad((signal) => api.module(itemId, { signal }), [itemId]);
  const ctx = useLoad(() => api.path(goalId), [goalId]);
  const model = useMemo(() => (ctx.data ? buildModel(ctx.data) : null), [ctx.data]);
  const outline = useMemo(() => (mod.data ? lessonOutline(mod.data.lesson) : null), [mod.data]);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState(null);
  const item = mod.data?.item;
  const refresherFor = (model && item && model.itemById[item.id]?.lane?.parentItem) || null;
  useDocumentTitle(item ? `${item.title} · Adaptive AI` : "Lesson · Adaptive AI");

  async function start() {
    setStarting(true);
    setStartError(null);
    try {
      const attempt = await api.startTest(itemId);
      onStart(attempt, {
        title: item.title,
        conceptId: item.concept_id,
        kind: item.kind,
        depth: item.depth,
        refresherFor: refresherFor?.title ?? null,
      });
    } catch (e) {
      setStartError(e);
      setStarting(false);
    }
  }

  if (mod.error)
    return (
      <Page width="lesson">
        <ErrorState error={mod.error} onRetry={mod.reload} title="Couldn't open this lesson" />
      </Page>
    );
  if (!mod.data) return <LessonSkeleton slow={mod.slow} />;

  const { lesson, video_url, served_by } = mod.data;
  const refresher = item.kind === "branch";
  const tone = refresher ? "bg-peach" : conceptLook(item.concept_id).fill;
  const blocked = blockedReason(item);
  return (
    <Page width="lesson">
      <div className="flex flex-wrap items-start gap-6">
        <article className="flex min-w-0 flex-[999_1_540px] flex-col gap-4">
          <header className={cx("relative flex flex-col gap-3.5 overflow-hidden rounded-hero p-[clamp(22px,4vw,40px)]", tone)}>
            <span aria-hidden="true" className="absolute -right-[30px] -top-[30px] size-40 rounded-full bg-white/45" />
            <div className="relative flex flex-wrap items-center gap-2.5">
              <Chip tone="ink">{refresher ? `Detour · depth ${item.depth}` : `Stop ${String(item.position + 1).padStart(2, "0")}`}</Chip>
              <span className="text-sm font-semibold text-ink-soft">
                {outline.minutes} min read · up to {TEST_SIZE}-question quiz
                {refresher && refresherFor ? ` · merges back to “${refresherFor.title}”` : ""}
              </span>
              <StatusChip status={item.status} size="sm" />
            </div>
            <Heading as="h1" size="lg" className="relative">
              {lesson.title}
            </Heading>
            {outline.intro && <p className="relative m-0 max-w-[620px] text-pretty text-lg text-ink-soft">{outline.intro}</p>}
          </header>
          {refresherFor && (
            <Callout tone="detour" icon={I.Branch} title="Why you're here">
              Your assessment for “{refresherFor.title}” showed a gap in {conceptName(item.concept_id)}. Pass this refresher and “{refresherFor.title}
              ” resumes exactly where you left it.
            </Callout>
          )}
          {outline.sections.map((s, i) => (
            <LessonSection key={s.id} n={i + 1} section={s} />
          ))}
          <Card tone="mint" radius="card" pad="none" className="flex flex-col gap-2.5 px-6 py-[22px]">
            <Heading as="h2" size="xs">
              Key takeaways
            </Heading>
            <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
              {outline.takeaways.map((t, i) => (
                <li key={i} className="flex items-start gap-2.5">
                  <IconDisc icon={I.Check} size="xs" className="mt-px bg-ink text-white" />
                  <span className="font-medium">{t}</span>
                </li>
              ))}
            </ul>
          </Card>
          <section aria-label="Quiz" className="flex flex-col gap-3 pt-1">
            <p className="m-0 text-sm text-ink-faint">
              Pass with {PASS_OVERALL * 100}% overall and no concept under {MIN_CONCEPT_SCORE * 100}%. A weak prerequisite opens a short refresher;
              this module waits for you.
            </p>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <Button variant="outline" size="md" onClick={onExit}>
                Back to map
              </Button>
              <Button arrow="play" disc={cx(tone, "text-ink")} loading={starting} disabled={!!blocked} onClick={start}>
                {starting ? "Preparing questions…" : `Take the quiz · up to ${TEST_SIZE} questions`}
              </Button>
            </div>
            {blocked && <p className="m-0 text-right text-sm text-ink-faint">{blocked}</p>}
            <InlineError error={startError} />
          </section>
        </article>
        <aside aria-label="Lesson context" className="flex flex-[1_1_280px] flex-col gap-3.5">
          <Card radius="card" pad="none" className="flex flex-col gap-3 p-5">
            <Heading as="h2" size="xxs">
              In this lesson
            </Heading>
            <ol className="m-0 flex list-none flex-col gap-3 p-0">
              {outline.sections.map((s, i) => (
                <li key={s.id}>
                  <a href={`#${s.id}`} className="flex items-center gap-2.5 text-[15px] font-medium text-ink no-underline hover:text-accent">
                    <NumberBadge n={i + 1} />
                    {s.title}
                  </a>
                </li>
              ))}
            </ol>
          </Card>
          {!ctx.error && <WhereItFits model={model} conceptId={item.concept_id} />}
          <Card
            as="a"
            href={video_url}
            target="_blank"
            rel="noreferrer"
            tone="butter"
            radius="card"
            pad="none"
            className="lift flex items-center gap-3.5 px-5 py-[18px] text-ink no-underline"
          >
            <IconDisc icon={I.Video} size="panel" className="bg-ink text-white" />
            <span className="flex-1">
              <span className="block font-bold">Prefer video?</span>
              <span className="block text-sm text-ink-soft">Search YouTube for {conceptName(item.concept_id)}</span>
            </span>
            <I.External className="size-4" />
          </Card>
          <p className="m-0 flex items-start gap-2.5 px-2 py-1 text-sm text-ink-faint">
            <Dot className={cx("mt-[7px]", isTemplate(served_by) ? "bg-detour" : "bg-mastery")} />
            {isTemplate(served_by)
              ? "Mock mode: lesson text is a template. Live mode lets an LLM write it."
              : `Lesson written by an LLM (${served_by}).`}
          </p>
        </aside>
      </div>
    </Page>
  );
}
