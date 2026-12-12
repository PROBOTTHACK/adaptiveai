// A remedial refresher (M8a): why it was opened, the mini-lesson, "Mark read", a short test, and what happened next
// (merged back into the waiting topics, or try again). The server grades and decides merging.
import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { itemKind, refresherCopy } from "../lib/branches.js";
import { percent } from "../lib/nodes.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { pollJob } from "../lib/jobs.js";
import * as I from "../ui/icons.jsx";
import { Button, Callout, Card, Chip, ErrorState, Heading, InlineError, Kicker, Loading, Skeleton } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";
import { WhyLink } from "../ui/WhyDrawer.jsx";
import { Answers, Quiz } from "./Node.jsx";
import { LessonBody } from "./NodeLesson.jsx";

function usePoll(jobId, onDone) {
  const [error, setError] = useState(null);
  useEffect(() => {
    if (!jobId) return undefined;
    const { promise, cancel } = pollJob(() => api.job(jobId));
    promise.then(onDone, setError);
    return cancel;
  }, [jobId, onDone]);
  return error;
}

export default function Remedial({ itemId, goalId, onBack, onOpenNode }) {
  const { data: item, error, reload } = useLoad(() => api.remedial(itemId), [itemId]);
  const [phase, setPhase] = useState({ name: "lesson" });
  const [actionError, setActionError] = useState(null);
  const [busy, setBusy] = useState(false);
  useDocumentTitle(`${item?.title ?? "Refresher"} · Adaptive AI`);
  const lessonJob = item?.lesson?.status === "preparing" ? item.lesson.job_id : null;
  const pollError = usePoll(lessonJob, reload);

  const start = useCallback(async () => {
    setActionError(null);
    try {
      const out = await api.remedialStart(itemId);
      if (out.status === "preparing") setPhase({ name: "preparing", jobId: out.job_id });
      else setPhase({ name: "quiz", test: out });
    } catch (e) {
      setActionError(e);
    }
  }, [itemId]);
  const testJob = phase.name === "preparing" ? phase.jobId : null;
  const testPollError = usePoll(testJob, start);

  const markRead = async () => {
    setBusy(true);
    setActionError(null);
    try {
      await api.remedialRead(itemId);
      reload();
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  };

  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!item)
    return (
      <Loading label="Loading the refresher">
        <Page width="medium">
          <Skeleton className="h-64 w-full" />
        </Page>
      </Loading>
    );
  const asNode = { id: item.id, title: item.title };
  if (phase.name === "quiz")
    return (
      <Quiz
        node={asNode}
        kind="branch"
        test={phase.test}
        send={(body, opts) => api.remedialSubmit(itemId, body, opts)}
        onResult={(result) => setPhase({ name: "result", test: phase.test, result })}
        onBack={() => setPhase({ name: "lesson" })}
      />
    );
  const back = (
    <div>
      <Button variant="ghost" size="sm" icon={I.ArrowLeft} onClick={onBack}>
        Back
      </Button>
    </div>
  );
  if (phase.name === "result") {
    const copy = refresherCopy(phase.result);
    return (
      <Page width="medium" gap="gap-6">
        <header className="flex flex-col gap-2 px-1 pt-2">
          <Kicker>Refresher test · {item.title}</Kicker>
          <Heading as="h1" size="xl">
            {percent(phase.result.score)}
          </Heading>
        </header>
        <Callout tone={copy.tone} icon={phase.result.passed ? I.Check : I.Info} title={copy.title}>
          <p className="m-0 mt-1">{copy.body}</p>
        </Callout>
        <Answers test={phase.test} result={phase.result} />
        <div className="flex flex-wrap gap-2.5">
          {phase.result.merged.map((m) => (
            <Button key={m.id} icon={I.ArrowRight} onClick={() => onOpenNode(m.id)}>
              Back to {m.title}
            </Button>
          ))}
          {!phase.result.passed && (
            <Button icon={I.Book} onClick={() => setPhase({ name: "lesson" })}>
              Read it again
            </Button>
          )}
          {phase.result.passed && !phase.result.merged.length && (
            <Button variant="outline" onClick={onBack}>
              Back
            </Button>
          )}
        </div>
      </Page>
    );
  }
  const lesson = item.lesson;
  return (
    <Page width="medium" gap="gap-6">
      {back}
      <header className="flex flex-col gap-3 px-1">
        <Kicker>Refresher · {itemKind(item)}</Kicker>
        <Heading as="h1" size="xl">
          {item.title}
        </Heading>
        {item.why && <p className="m-0 text-[15px] text-ink-soft">Why: {item.why}</p>}
        {item.parents.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-sm text-ink-faint">
            <span>Waiting on it:</span>
            {item.parents.map((p) => (
              <Chip key={p.id} tone="detourSoft" size="sm">
                {p.title}
              </Chip>
            ))}
            <WhyLink goalId={goalId} nodeId={item.parents[0].id} title={`Why was ${item.parents[0].title} paused?`} />
          </div>
        )}
        {item.parents.length === 0 && goalId && (
          <div>
            <WhyLink goalId={goalId} title="Why this refresher?" />
          </div>
        )}
      </header>
      {item.status !== "open" && (
        <Callout tone="mastery" icon={I.Check} title="Finished">
          <p className="m-0 mt-1">{item.status === "pruned" ? "No longer needed: you covered it another way." : "You passed this refresher."}</p>
        </Callout>
      )}
      {lesson.status === "preparing" ? (
        <Card pad="lg" className="flex flex-col gap-3" aria-live="polite">
          <Heading as="h2" size="sm">
            {lesson.message}
          </Heading>
          {!pollError && <Skeleton className="h-3 w-full" />}
          <InlineError error={pollError} />
        </Card>
      ) : (
        <>
          {lesson.lesson.summary && <p className="m-0 max-w-[680px] text-pretty text-ink-soft">{lesson.lesson.summary.split(/(?<=[.!?])\s/)[0]}</p>}
          <LessonBody data={lesson} />
        </>
      )}
      {item.status === "open" && lesson.status === "ready" && (
        <Card pad="lg" className="flex flex-col gap-3">
          <Heading as="h2" size="sm">
            Short test
          </Heading>
          <p className="m-0 text-ink-soft">3-4 questions. 70% finishes the refresher; when every refresher of a topic is done, the topic opens again.</p>
          {phase.name === "preparing" && !testPollError && <p className="m-0 text-sm text-ink-faint">Preparing the questions…</p>}
          <InlineError error={testPollError} />
          <div className="flex flex-wrap gap-2.5">
            {!item.lesson_done ? (
              <Button icon={I.Check} loading={busy} onClick={markRead}>
                Mark read
              </Button>
            ) : (
              <Button icon={I.Clipboard} disabled={phase.name === "preparing"} onClick={start}>
                Take the test
              </Button>
            )}
          </div>
        </Card>
      )}
      <InlineError error={actionError} />
    </Page>
  );
}
