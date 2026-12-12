// One roadmap lesson (M7): the lesson (summary, sections with code and practice, takeaways), the sources it was written
// from (what each contributed), a "not grounded" notice when there were none, a YouTube search link and "Mark complete".
// Code samples are never run by the server: each one carries an "Unverified" chip.
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { pollJob } from "../lib/jobs.js";
import { lessonOutline } from "../lib/lessonView.js";
import { groundingCopy, sourceList, videoHref } from "../lib/lessons.js";
import { CodeBlock, NumberBadge, Steps } from "../ui/content.jsx";
import * as I from "../ui/icons.jsx";
import { Button, Callout, Card, Chip, ErrorState, Heading, InlineError, Kicker, Loading, Skeleton } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";

function Section({ n, section }) {
  return (
    <Card as="section" radius="card" pad="none" className="flex flex-col gap-3 p-[clamp(18px,3vw,28px)]">
      <div className="flex flex-wrap items-center gap-3">
        <NumberBadge n={n} tone="solid" />
        <Heading size="sm">{section.title}</Heading>
        {section.code && (
          <Chip tone="detourSoft" size="sm" icon={I.Alert}>
            Unverified code
          </Chip>
        )}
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

function Sources({ sources }) {
  if (!sources.length) return null;
  return (
    <Card pad="md" className="flex flex-col gap-3">
      <Heading as="h2" size="xs">
        Sources
      </Heading>
      <ul className="m-0 flex list-none flex-col gap-3 p-0">
        {sources.map((s) => (
          <li key={s.url} className="flex flex-col gap-0.5">
            <a href={s.url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1.5 font-semibold text-ink underline">
              {s.title}
              <I.External className="size-3.5 shrink-0" />
            </a>
            {s.host && <span className="text-xs text-ink-faint">{s.host}</span>}
            {s.contributed && <span className="text-sm text-ink-soft">{s.contributed}</span>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** Lesson content shared with refreshers (M8a): grounding notice, sections, takeaways, sources, video link. */
export function LessonBody({ data }) {
  const outline = lessonOutline(data.lesson);
  const notice = groundingCopy(data);
  const sources = sourceList(data.sources);
  const video = videoHref(data.video_link);
  return (
    <>
      <Callout tone={notice.tone} icon={data.grounded ? I.Check : I.Alert} title={notice.title}>
        <p className="m-0 mt-1">{notice.body}</p>
      </Callout>
      {outline.sections.map((s, i) => (
        <Section key={s.id} n={i + 1} section={s} />
      ))}
      <Card pad="md" className="flex flex-col gap-3">
        <Heading as="h2" size="xs">
          Key takeaways
        </Heading>
        <ul className="m-0 flex list-disc flex-col gap-1.5 pl-5 text-ink-soft">
          {outline.takeaways.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      </Card>
      <Sources sources={sources} />
      {video && (
        <a href={video} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 font-semibold text-ink underline">
          <I.Video className="size-4" />
          Find videos on YouTube
        </a>
      )}
    </>
  );
}

export default function NodeLesson({ nodeId, lessonKey, onBack, onOpenLesson }) {
  const { data, error, reload } = useLoad(() => api.nodeLesson(nodeId, lessonKey), [nodeId, lessonKey]);
  const [jobError, setJobError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [doneError, setDoneError] = useState(null);
  const [done, setDone] = useState(false);
  const opened = useRef(Date.now());
  useDocumentTitle(`${data?.lesson_meta?.title ?? "Lesson"} · Adaptive AI`);
  const jobId = data?.status === "preparing" ? data.job_id : null;
  useEffect(() => {
    if (!jobId) return undefined;
    const { promise, cancel } = pollJob(() => api.job(jobId));
    promise.then(reload, setJobError);
    return cancel;
  }, [jobId, reload]);
  const outline = useMemo(() => (data?.status === "ready" ? lessonOutline(data.lesson) : null), [data]);

  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!data)
    return (
      <Loading label="Loading the lesson">
        <Page width="medium">
          <Skeleton className="h-64 w-full" />
        </Page>
      </Loading>
    );
  const back = (
    <div>
      <Button variant="ghost" size="sm" icon={I.ArrowLeft} onClick={onBack}>
        Topic
      </Button>
    </div>
  );
  if (data.status === "preparing")
    return (
      <Page width="medium" gap="gap-6">
        {back}
        <Card pad="lg" className="flex flex-col gap-3" aria-live="polite">
          <Heading as="h2" size="sm">
            {data.message}
          </Heading>
          <p className="m-0 text-ink-soft">The lesson is written from a few web pages about it, then checked. This usually takes under a minute.</p>
          {!jobError && <Skeleton className="h-3 w-full" />}
          <InlineError error={jobError} />
        </Card>
      </Page>
    );

  const meta = data.lesson_meta;
  const isDone = done || data.done;
  const complete = async () => {
    setBusy(true);
    setDoneError(null);
    try {
      const minutes = Math.min(600, Math.round((Date.now() - opened.current) / 60000));
      await api.completeLesson(nodeId, lessonKey, minutes);
      setDone(true);
      if (data.next_key) onOpenLesson(data.next_key);
      else onBack();
    } catch (e) {
      setDoneError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Page width="medium" gap="gap-6">
      {back}
      <header className="flex flex-col gap-3 px-1">
        <Kicker>
          Day {meta.day_index} · {meta.est_minutes} min
        </Kicker>
        <Heading as="h1" size="xl">
          {data.lesson.title}
        </Heading>
        {outline.intro && <p className="m-0 max-w-[680px] text-pretty text-lg text-ink-soft">{outline.intro}</p>}
        <ul className="m-0 flex list-disc flex-col gap-1 pl-5 text-ink-soft">
          {meta.objectives.map((o) => (
            <li key={o}>{o}</li>
          ))}
        </ul>
      </header>
      <LessonBody data={data} />
      <div className="flex flex-wrap items-center gap-2.5">
        {data.prev_key && (
          <Button variant="outline" icon={I.ArrowLeft} onClick={() => onOpenLesson(data.prev_key)}>
            Previous
          </Button>
        )}
        {isDone ? (
          <>
            <Chip tone="mastery" icon={I.Check}>
              Completed
            </Chip>
            {data.next_key && (
              <Button variant="outline" onClick={() => onOpenLesson(data.next_key)}>
                Next lesson
              </Button>
            )}
          </>
        ) : (
          <Button icon={I.Check} loading={busy} onClick={complete}>
            {data.next_key ? "Mark complete and continue" : "Mark complete"}
          </Button>
        )}
      </div>
      <InlineError error={doneError} />
    </Page>
  );
}
