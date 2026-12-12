// Roadmap topic: "Test out" (diagnostic) or "Start learning" (M6), the topic's daily lessons (M7), the topic (gate) test
// once 80% of the lessons are done, and its result. The server grades and decides every status; answers and
// explanations arrive only with the result.
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { pollJob } from "../lib/jobs.js";
import { actionCopy, itemKind, pausedText } from "../lib/branches.js";
import { gateShare, gateText, lessonRows, nextLessonKey } from "../lib/lessons.js";
import { answeredCount, checklist, isDone, outcomeCopy, percent, statusChip } from "../lib/nodes.js";
import { createSubmitter } from "../lib/submission.js";
import * as I from "../ui/icons.jsx";
import { OptionList, QuestionCard, QuestionChip } from "../ui/Question.jsx";
import { Button, Callout, Card, Chip, ErrorState, Heading, InlineError, Kicker, Loading, Meter, Segments, Skeleton } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";
import { WhyLink } from "../ui/WhyDrawer.jsx";

const KIND_LABEL = { diagnostic: "Diagnostic", gate: "Topic test", branch: "Refresher test" };

function Header({ node, onBack }) {
  const chip = statusChip(node.status);
  return (
    <header className="flex flex-col gap-3 px-1 pt-2">
      <div>
        <Button variant="ghost" size="sm" icon={I.ArrowLeft} onClick={onBack}>
          Dashboard
        </Button>
      </div>
      <Kicker>{node.kind === "project" ? "Project" : "Topic"}</Kicker>
      <Heading as="h1" size="xl">
        {node.title}
      </Heading>
      <div className="flex flex-wrap items-center gap-2">
        {chip && <Chip tone={chip.tone}>{chip.label}</Chip>}
        <Chip tone="outline">{node.priority === "must_have" ? "Core" : "Optional"}</Chip>
        <WhyLink goalId={node.goal_id} nodeId={node.id} title={`Why is ${node.title} here?`} />
      </div>
      {node.summary && <p className="m-0 text-[15px] text-ink-soft">{node.summary}</p>}
    </header>
  );
}

function Checklist({ node }) {
  const rows = checklist(node);
  if (!rows.length) return null;
  return (
    <Card pad="md" className="flex flex-col gap-3">
      <Heading as="h2" size="xs">
        {node.status === "partial" ? "Left to learn" : "What to study"}
      </Heading>
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {rows.map((r) => (
          <li key={r.key} className="flex items-center gap-2.5">
            {r.weak ? <I.Flag className="size-4 shrink-0 text-detour-ink" /> : <I.Book className="size-4 shrink-0 text-ink-faint" />}
            <span className="font-semibold text-ink">{r.title}</span>
            {r.weak && (
              <Chip tone="detourSoft" size="sm">
                Weak spot
              </Chip>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Lessons({ node, onOpenLesson }) {
  const { data, error, reload } = useLoad(() => api.syllabus(node.id), [node.id]);
  const [jobError, setJobError] = useState(null);
  const jobId = data?.status === "preparing" ? data.job_id : null;
  useEffect(() => {
    if (!jobId) return undefined;
    const { promise, cancel } = pollJob(() => api.job(jobId));
    promise.then(reload, setJobError);
    return cancel;
  }, [jobId, reload]);
  if (error) return <InlineError error={error} />;
  if (!data) return <Skeleton className="h-40 w-full" />;
  if (data.status === "preparing")
    return (
      <Card pad="md" className="flex flex-col gap-3" aria-live="polite">
        <Heading as="h2" size="xs">
          Preparing your lessons…
        </Heading>
        <p className="m-0 text-ink-soft">{data.message}</p>
        {!jobError && <Skeleton className="h-3 w-full" />}
        <InlineError error={jobError} />
      </Card>
    );
  const rows = lessonRows(data);
  const next = nextLessonKey(data);
  return (
    <Card pad="md" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Heading as="h2" size="xs">
          {node.status === "partial" ? "Lessons for your weak spots" : "Lessons"}
        </Heading>
        {next && (
          <Button size="sm" icon={I.Book} onClick={() => onOpenLesson(next)}>
            {rows.some((r) => r.done) ? "Continue" : "Start lesson 1"}
          </Button>
        )}
      </div>
      <Meter value={gateShare(data)} label={gateText(data)} />
      <p className="m-0 text-sm text-ink-faint">{gateText(data)}</p>
      <ol className="m-0 flex list-none flex-col gap-1.5 p-0">
        {rows.map((r) => (
          <li key={r.key}>
            <button
              type="button"
              onClick={() => onOpenLesson(r.key)}
              className="flex min-h-11 w-full cursor-pointer items-center gap-3 rounded-[14px] bg-canvas px-3 py-2 text-left hover:bg-canvas-deep"
            >
              {r.done ? <I.Check className="size-4 shrink-0 text-mastery-deep" /> : <span className="w-4 shrink-0 text-center font-mono text-xs text-ink-faint">{r.day}</span>}
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate font-semibold text-ink">{r.title}</span>
                {r.subtopic && <span className="truncate text-xs text-ink-faint">{r.subtopic}</span>}
              </span>
              {r.kind !== "Lesson" && (
                <Chip tone="outline" size="sm">
                  {r.kind}
                </Chip>
              )}
              <span className="shrink-0 text-[13px] font-semibold text-ink-faint">{r.minutes} min</span>
            </button>
          </li>
        ))}
      </ol>
    </Card>
  );
}

/** Roadmap finished: every must-have topic is passed or tested out, and Python issued the certificate. */
function CompleteCallout({ onCredentials }) {
  return (
    <Callout tone="mastery" icon={I.FinishFlag} title="Roadmap complete: certificate issued">
      <p className="m-0 mt-1">Every core topic is done. Your certificate has a public ID anyone can verify.</p>
      {onCredentials && (
        <div className="mt-3">
          <Button size="sm" icon={I.Check} onClick={onCredentials}>
            View certificate
          </Button>
        </div>
      )}
    </Callout>
  );
}

function Detail({ node, onStart, onChanged, onBack, onOpenLesson, onOpenItem, onCredentials }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const act = (name, fn) => async () => {
    setBusy(name);
    setError(null);
    try {
      await fn();
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };
  return (
    <Page width="medium" gap="gap-6">
      <Header node={node} onBack={onBack} />
      {node.status === "locked" && (
        <Callout icon={I.Lock} title="Not yet">
          <p className="m-0 mt-1">Finish these first: {node.prereqs.filter((p) => !isDone(p.status)).map((p) => p.title).join(", ")}.</p>
        </Callout>
      )}
      {node.status === "paused" && (
        <Callout tone="detour" icon={I.Flag} title="Refresher first">
          <p className="m-0 mt-1">{pausedText(node.paused_on)}</p>
          <ItemButtons items={node.paused_on} onOpenItem={onOpenItem} />
        </Callout>
      )}
      {isDone(node.status) && (
        <Callout tone="mastery" icon={I.Check} title={node.status === "skipped" ? "You tested out of this topic" : "Topic passed"}>
          {node.last?.diagnostic && <p className="m-0 mt-1">Diagnostic: {percent(node.last.diagnostic.score)}</p>}
          {node.last?.gate && <p className="m-0 mt-1">Topic test: {percent(node.last.gate.score)}</p>}
        </Callout>
      )}
      {node.goal_complete && <CompleteCallout onCredentials={onCredentials} />}
      {node.placeholder && !isDone(node.status) && (
        <Callout tone="accent" icon={I.Info} title="Practice questions (mock mode)">
          <p className="m-0 mt-1">
            No real questions exist for this topic yet, so its tests use simple placeholder questions about what the topic covers. In live mode the AI
            writes real questions, a second AI checks them, and they are saved for this role.
          </p>
        </Callout>
      )}
      {node.needs_live && (
        <Callout tone="detour" icon={I.Alert} title="No questions for this topic yet">
          <p className="m-0 mt-1">Tests for this roadmap need live mode (LLM_MODE=live). The MERN and AI Engineer roadmaps work offline.</p>
        </Callout>
      )}
      {node.can_diagnose && (
        <Card pad="lg" className="flex flex-col gap-4">
          <Heading as="h2" size="sm">
            Already know this?
          </Heading>
          <p className="m-0 text-ink-soft">
            Take a short diagnostic ({node.subtopics.length} subtopics). Score 75% or more and you skip the topic; do well on some parts and only the weak ones stay.
          </p>
          {node.hard_next && (
            <p className="m-0 text-sm text-ink-soft">
              You tested out of 3 topics in a row, so this diagnostic uses harder questions first. That keeps "tested out" honest.
            </p>
          )}
          <div className="flex flex-wrap gap-2.5">
            <Button icon={I.Target} disabled={node.needs_live || busy} onClick={() => onStart("diagnostic")}>
              Test out
            </Button>
            <Button variant="outline" icon={I.Book} loading={busy === "learn"} disabled={Boolean(busy)} onClick={act("learn", () => api.learnNode(node.id))}>
              Start learning
            </Button>
          </div>
        </Card>
      )}
      {node.kind === "project" && node.status === "open" && (
        <Card pad="lg" className="flex flex-col gap-4">
          <Heading as="h2" size="sm">
            Build it
          </Heading>
          <p className="m-0 text-ink-soft">Projects have no test. Build it using the checklist below, then mark it done.</p>
          <div>
            <Button icon={I.FinishFlag} loading={busy === "complete"} onClick={act("complete", () => api.completeNode(node.id))}>
              Mark project done
            </Button>
          </div>
        </Card>
      )}
      {node.kind === "project" && node.status === "open" && <Checklist node={node} />}
      {node.kind !== "project" && ["open", "partial", "paused"].includes(node.status) && <Lessons node={node} onOpenLesson={onOpenLesson} />}
      {node.kind !== "project" && (node.status === "open" || node.status === "partial") && (
        <Card pad="lg" className="flex flex-col gap-4">
          <Heading as="h2" size="sm">
            Topic test
          </Heading>
          <p className="m-0 text-ink-soft">5 questions, mostly on your weak spots, plus one review question from an earlier topic that doesn't count. 70% passes and unlocks what comes next.</p>
          {node.last?.gate && <p className="m-0 text-sm text-ink-faint">Last try: {percent(node.last.gate.score)}</p>}
          {!node.can_gate && node.gate_note && <p className="m-0 text-sm font-semibold text-ink">{node.gate_note}</p>}
          <div>
            <Button icon={I.Clipboard} disabled={node.needs_live || !node.can_gate} onClick={() => onStart("gate")}>
              {node.last?.gate ? "Try again" : "Take the topic test"}
            </Button>
          </div>
        </Card>
      )}
      <InlineError error={error} />
    </Page>
  );
}

function Preparing({ node, jobId, onReady, onBack }) {
  const [error, setError] = useState(null);
  useEffect(() => {
    if (!jobId) return undefined;
    const { promise, cancel } = pollJob(() => api.job(jobId));
    promise.then(onReady, setError);
    return cancel;
  }, [jobId, onReady]);
  return (
    <Page width="medium" gap="gap-6">
      <Header node={node} onBack={onBack} />
      <Card pad="lg" className="flex flex-col gap-3" aria-live="polite">
        <Heading as="h2" size="sm">
          Preparing your questions…
        </Heading>
        <p className="m-0 text-ink-soft">Questions are written, then checked by a second AI model; only questions it answers the same way are kept. This usually takes under a minute.</p>
        {!error && <Skeleton className="h-3 w-full" />}
        <InlineError error={error} />
      </Card>
    </Page>
  );
}

/** A test in progress. `send(body, {signal})` submits it (default: the topic's diagnostic/gate endpoint). */
export function Quiz({ node, kind, test, onResult, onBack, send: sendFn }) {
  const [i, setI] = useState(0);
  const [answers, setAnswers] = useState({});
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const submit = useMemo(() => createSubmitter(), [test.attempt_id]);
  const qs = test.questions;
  const q = qs[i];
  const answered = answeredCount(qs, answers);
  async function send() {
    setBusy(true);
    setError(null);
    const body = { attempt_id: test.attempt_id, answers };
    const out = await submit((signal) => (sendFn ? sendFn(body, { signal }) : api.submitNodeTest(node.id, kind, body, { signal })));
    setBusy(false);
    if (out.kind === "graded") onResult(out.result);
    else setError(new Error(out.message || "The answers couldn't be submitted. Try again."));
  }
  return (
    <Page width="medium" gap="gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3 px-1 pt-2">
        <Button variant="ghost" size="sm" icon={I.ArrowLeft} onClick={onBack}>
          Leave
        </Button>
        <Kicker>
          {KIND_LABEL[kind]} · {node.title}
        </Kicker>
      </div>
      <Segments total={qs.length} current={i} isDone={(k) => answers[qs[k].id] !== undefined} onJump={setI} label="Questions" />
      {test.placeholder && <p className="m-0 px-1 text-sm text-ink-faint">Practice placeholder questions (mock mode): real questions come from live mode.</p>}
      {test.hard && <p className="m-0 px-1 text-sm text-ink-soft">{test.hard_note}</p>}
      <QuestionCard q={q} index={i} total={qs.length} chip={<QuestionChip>{q.subtopic || node.title}</QuestionChip>}>
        <OptionList q={q} value={answers[q.id]} onChange={(v) => setAnswers((a) => ({ ...a, [q.id]: v }))} />
      </QuestionCard>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button variant="outline" size="md" icon={I.ArrowLeft} disabled={i === 0} onClick={() => setI(i - 1)}>
          Back
        </Button>
        {i < qs.length - 1 ? (
          <Button size="md" icon={I.ArrowRight} onClick={() => setI(i + 1)}>
            Next
          </Button>
        ) : (
          <Button size="md" icon={I.Check} loading={busy} disabled={answered < qs.length} onClick={send}>
            {answered < qs.length ? `${qs.length - answered} unanswered` : "Submit"}
          </Button>
        )}
      </div>
      <InlineError error={error} />
    </Page>
  );
}

/** Answers with explanations, after a submit. */
export function Answers({ test, result }) {
  const byId = Object.fromEntries(test.questions.map((q) => [q.id, q]));
  return (
    <Card pad="md" className="flex flex-col gap-4">
      <Heading as="h2" size="xs">
        Answers
      </Heading>
      <ol className="m-0 flex list-decimal flex-col gap-4 pl-5">
        {result.per_question.map((r) => {
          const q = byId[r.question_id];
          return (
            <li key={r.question_id} className="text-sm">
              <p className="m-0 font-semibold text-ink">{q?.question}</p>
              <p className={r.correct ? "m-0 mt-1 text-mastery-deep" : "m-0 mt-1 text-detour-ink"}>
                {r.correct ? "Correct" : "Missed"}: {q?.options[r.correct_index]}
              </p>
              <p className="m-0 mt-1 text-ink-soft">{r.explanation}</p>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function ItemButtons({ items, onOpenItem }) {
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {items.map((it) => (
        <Button key={it.id} size="sm" icon={I.Flag} onClick={() => onOpenItem(it.id)}>
          {it.title} · {itemKind(it)}
        </Button>
      ))}
    </div>
  );
}

function Result({ node, test, result, onDone, onOpenItem, onCredentials }) {
  const copy = outcomeCopy(result);
  const action = actionCopy(result);
  return (
    <Page width="medium" gap="gap-6">
      <header className="flex flex-col gap-2 px-1 pt-2">
        <Kicker>
          {KIND_LABEL[result.kind]} · {node.title}
        </Kicker>
        <Heading as="h1" size="xl">
          {percent(result.score)}
        </Heading>
      </header>
      {action ? (
        <Callout tone={action.tone} icon={I.Flag} title={action.title}>
          <p className="m-0 mt-1">{action.body}</p>
          {result.branch?.length > 0 && <ItemButtons items={result.branch} onOpenItem={onOpenItem} />}
        </Callout>
      ) : (
        <Callout tone={copy.tone} icon={result.passed ? I.Check : I.Info} title={copy.title}>
          <p className="m-0 mt-1">{copy.body}</p>
        </Callout>
      )}
      {result.new_certificates?.length > 0 && <CompleteCallout onCredentials={onCredentials} />}
      <Card pad="md" className="flex flex-col gap-3">
        <Heading as="h2" size="xs">
          By subtopic
        </Heading>
        {result.per_subtopic.map((s) => (
          <div key={s.key} className="flex flex-col gap-1">
            <span className="flex justify-between text-sm font-semibold">
              <span>{s.title}</span>
              <span className="tabular-nums">{percent(s.score)}</span>
            </span>
            <Meter value={s.score} tone={s.score >= 0.75 ? "mastery" : "accent"} label={s.title} />
          </div>
        ))}
        {result.review && <p className="m-0 text-sm text-ink-faint">Review question (not counted): {result.review.correct ? "correct" : "missed"}.</p>}
      </Card>
      <Answers test={test} result={result} />
      <div>
        <Button icon={I.ArrowRight} onClick={onDone}>
          Continue
        </Button>
      </div>
    </Page>
  );
}

export default function NodeView({ nodeId, onBack, onOpenLesson, onOpenItem, onCredentials }) {
  const { data: node, error, reload } = useLoad(() => api.node(nodeId), [nodeId]);
  const [phase, setPhase] = useState({ name: "detail" });
  const [startError, setStartError] = useState(null);
  useDocumentTitle(`${node?.title ?? "Topic"} · Adaptive AI`);
  const start = useCallback(
    async (kind) => {
      setStartError(null);
      try {
        const out = await api.startNodeTest(nodeId, kind);
        if (out.status === "preparing") setPhase({ name: "preparing", kind, jobId: out.job_id });
        else setPhase({ name: "quiz", kind, test: out });
      } catch (e) {
        setStartError(e);
      }
    },
    [nodeId]
  );
  const back = () => {
    setPhase({ name: "detail" });
    reload();
  };
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!node)
    return (
      <Loading>
        <Page width="medium">
          <Skeleton className="h-40 w-full" />
        </Page>
      </Loading>
    );
  if (phase.name === "preparing")
    return <Preparing node={node} jobId={phase.jobId} onReady={() => start(phase.kind)} onBack={back} />;
  if (phase.name === "quiz")
    return <Quiz node={node} kind={phase.kind} test={phase.test} onResult={(result) => setPhase({ ...phase, name: "result", result })} onBack={back} />;
  if (phase.name === "result")
    return <Result node={node} test={phase.test} result={phase.result} onDone={back} onOpenItem={onOpenItem} onCredentials={onCredentials} />;
  return (
    <>
      <Detail node={node} onStart={start} onChanged={reload} onBack={onBack} onOpenLesson={onOpenLesson} onOpenItem={onOpenItem} onCredentials={onCredentials} />
      {startError && (
        <Page width="medium">
          <InlineError error={startError} />
        </Page>
      )}
    </>
  );
}
