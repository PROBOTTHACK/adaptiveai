// Module quiz: one question per pastel card, step segments with answered/flagged states, review, in-page confirm.
// Answers stay local until submit; correctness is only known from the server's response.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { CONFIRMED_KINDS, clearDraft, draftFor, makeDraft, saveDraft, sessionStore } from "../lib/draft.js";
import { conceptName } from "../lib/graph.js";
import { plural } from "../lib/format.js";
import { useDocumentTitle, useNavGuard } from "../lib/hooks.js";
import { MIN_CONCEPT_SCORE, PASS_OVERALL } from "../lib/rules.js";
import { SUBMIT_TIMEOUT_MS, createSubmitter } from "../lib/submission.js";
import * as I from "../ui/icons.jsx";
import { OptionList, QuestionCard, QuestionChip, useQuestionKeys } from "../ui/Question.jsx";
import { Button, Callout, Card, Chip, Heading, Kbd, Kicker, Segments, pastelAt } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";

const LEAVE = "Leave the quiz? Your selected answers will be discarded.";

const UNCERTAIN_WHY = {
  timeout: `The server didn't answer within ${SUBMIT_TIMEOUT_MS / 1000} seconds.`,
  network: "The connection dropped before a response arrived.",
  server: "The server reported an error while grading.",
};

/** What we know after a failed submit, and the safe ways forward. */
function SubmitFailure({ failure, busy, onCheckAgain, onDashboard, onLesson, onBack }) {
  const copy = {
    uncertain: {
      title: "We couldn't confirm your result",
      body: `${UNCERTAIN_WHY[failure.reason]} Your answers may or may not have been graded, and they're still selected here. Checking again is safe: the server grades an attempt only once and refuses a duplicate, so you'll find out which happened.`,
    },
    already_graded: {
      title: "This attempt was already graded",
      body: "The server recorded these answers earlier and won't grade them twice. Your dashboard shows the updated path.",
    },
    stale: { title: "This attempt can't be submitted any more", body: `${failure.message}. Go back to the lesson and start a new quiz.` },
    rejected: { title: "The server rejected the submission", body: `${failure.message}. Nothing was graded.` },
  }[failure.kind];
  return (
    <Card role="alert" tone="peach" radius="card" className="flex flex-col gap-3">
      <p className="m-0 flex items-center gap-2 font-extrabold">
        <I.Alert className="size-4 shrink-0" />
        {copy.title}
      </p>
      <p className="m-0 text-ink-soft">{copy.body}</p>
      <div className="flex flex-wrap gap-2.5">
        {failure.kind === "uncertain" && (
          <Button size="md" icon={I.Refresh} loading={busy} onClick={onCheckAgain}>
            {busy ? "Checking…" : "Check again"}
          </Button>
        )}
        {(failure.kind === "uncertain" || failure.kind === "already_graded") && (
          <Button size="md" variant={failure.kind === "already_graded" ? "primary" : "outline"} disabled={busy} onClick={onDashboard}>
            Open dashboard
          </Button>
        )}
        {failure.kind === "stale" && (
          <Button size="md" onClick={onLesson}>
            Back to lesson
          </Button>
        )}
        {failure.kind === "rejected" && (
          <Button size="md" variant="outline" onClick={onBack}>
            Back to review
          </Button>
        )}
      </div>
    </Card>
  );
}

function Review({ questions, answers, flags, own, onEdit, children }) {
  const left = questions.filter((x) => answers[x.id] === undefined).length;
  const covers = {};
  questions.forEach((q) => (covers[q.concept_id] = (covers[q.concept_id] || 0) + 1));
  return (
    <Card className="flex animate-rise flex-col gap-5 p-[clamp(20px,3vw,32px)]">
      <div>
        <Kicker>Review</Kicker>
        <Heading as="h1" size="md">
          Check before you submit
        </Heading>
        <p className="m-0 mt-1 text-ink-soft">
          {left === 0 ? "Every question is answered." : `${plural(left, "question")} still need an answer.`}
          {flags.size > 0 && ` ${flags.size} flagged for another look.`}
        </p>
      </div>
      <ol className="m-0 flex list-none flex-col gap-2 p-0">
        {questions.map((x, i) => (
          <li key={x.id} className="flex items-center gap-3 rounded-[18px] bg-canvas px-4 py-3">
            <span className="w-6 font-mono text-xs text-ink-faint">{String(i + 1).padStart(2, "0")}</span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-semibold">{x.question}</span>
              <span className="block text-[13px] text-ink-faint">{conceptName(x.concept_id)}</span>
            </span>
            {flags.has(x.id) && (
              <Chip size="sm" tone="detourSoft" icon={I.Flag}>
                Flagged
              </Chip>
            )}
            <Chip size="sm" tone={answers[x.id] !== undefined ? "mastery" : "peach"}>
              {answers[x.id] !== undefined ? "Answered" : "Unanswered"}
            </Chip>
            <Button size="sm" variant="ghost" aria-label={`Edit question ${i + 1}`} onClick={() => onEdit(i)}>
              Edit
            </Button>
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap gap-2">
        {Object.entries(covers).map(([c, k]) => (
          <Chip key={c} tone="locked" size="sm">
            {conceptName(c)}
            {c !== own && " · prerequisite"} ×{k}
          </Chip>
        ))}
      </div>
      {children}
    </Card>
  );
}

export default function Assessment({ userId, goalId, itemId, attempt, meta = {}, onResult, onExit, onDashboard }) {
  const questions = attempt.questions;
  const n = questions.length;
  // A draft for exactly this user + attempt (left by a page refresh) seeds the answers; see lib/draft.js.
  const [restored] = useState(() => draftFor(sessionStore(), userId, attempt.attempt_id));
  const [idx, setIdx] = useState(restored?.idx ?? 0);
  const [answers, setAnswers] = useState(restored?.answers ?? {});
  const [flags, setFlags] = useState(() => new Set());
  const [phase, setPhase] = useState("answer");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState(null);
  const submitter = useRef(null);
  submitter.current ??= createSubmitter();
  const headingRef = useRef(null);
  const q = questions[idx];
  const left = questions.filter((x) => answers[x.id] === undefined).length;
  const refresher = meta.kind === "branch";
  useDocumentTitle(`Quiz · ${meta.title ?? "Module"} · Adaptive AI`);

  const pick = useCallback((i) => setAnswers((a) => ({ ...a, [questions[idx].id]: i })), [idx, questions]);
  const next = useCallback(() => (idx < n - 1 ? setIdx((i) => i + 1) : setPhase("review")), [idx, n]);
  const prev = useCallback(() => setIdx((i) => Math.max(0, i - 1)), []);
  useQuestionKeys({ count: q?.options.length ?? 0, onPick: pick, onNext: next, onPrev: prev, enabled: phase === "answer" && !busy });
  useEffect(() => {
    if (phase === "answer") headingRef.current?.focus({ preventScroll: true });
  }, [idx, phase]);

  // Kept until the server confirms an outcome (or the learner confirms leaving). Failures that leave the grade unknown keep it.
  const finished = useRef(false);
  useEffect(() => {
    if (!finished.current) saveDraft(sessionStore(), makeDraft({ userId, goalId, itemId, attempt, meta, answers, idx }));
  }, [userId, goalId, itemId, attempt, meta, answers, idx]);
  const dropDraft = () => {
    finished.current = true;
    clearDraft(sessionStore(), attempt.attempt_id);
  };
  useNavGuard(LEAVE, dropDraft);

  const toggleFlag = () =>
    setFlags((f) => {
      const c = new Set(f);
      c.has(q.id) ? c.delete(q.id) : c.add(q.id);
      return c;
    });
  const jump = (i) => {
    setIdx(i);
    setPhase("answer");
    setConfirming(false);
  };

  // One request per click (the submitter ignores duplicates), bounded by a timeout, never retried on its own.
  async function submit() {
    setBusy(true);
    setFailure(null);
    try {
      const out = await submitter.current((signal) => api.submitTest(itemId, attempt.attempt_id, answers, { signal }));
      if (out.kind === "graded") {
        dropDraft();
        onResult(out.result);
      } else {
        if (CONFIRMED_KINDS.has(out.kind)) dropDraft();
        setFailure(out);
        setConfirming(false);
      }
    } finally {
      setBusy(false);
    }
  }

  const restoredCount = restored ? Object.keys(restored.answers).length : 0;
  return (
    <Page width="narrow">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="m-0 font-bold">
          {refresher ? `Detour quiz · ${meta.title}` : meta.title}
          {meta.refresherFor && <span className="font-medium text-ink-faint"> · merges back to “{meta.refresherFor}”</span>}
        </p>
        <div className="flex items-center gap-2">
          <Segments
            total={n}
            current={phase === "answer" ? idx : -1}
            isDone={(i) => answers[questions[i].id] !== undefined}
            isFlagged={(i) => flags.has(questions[i].id)}
            onJump={jump}
            label="Quiz questions"
          />
          <span className="ml-2 text-[13px] font-semibold text-ink-faint">Pass {PASS_OVERALL * 100}%</span>
        </div>
      </div>
      {restoredCount > 0 && (
        <Callout role="status" tone="accent" icon={I.Refresh}>
          Restored {plural(restoredCount, "answer")} from before the page reloaded.
        </Callout>
      )}
      {phase === "review" ? (
        <Review questions={questions} answers={answers} flags={flags} own={meta.conceptId} onEdit={jump}>
          {failure ? (
            <SubmitFailure
              failure={failure}
              busy={busy}
              onCheckAgain={submit}
              onDashboard={onDashboard}
              onLesson={onExit}
              onBack={() => setFailure(null)}
            />
          ) : confirming ? (
            <Card role="alertdialog" aria-labelledby="confirm-title" tone="butter" radius="card" className="flex flex-col gap-3">
              <p id="confirm-title" className="m-0 font-extrabold">
                Submit for grading?
              </p>
              <p className="m-0 text-ink-soft">
                Answers can't be changed afterwards. The server grades them against {PASS_OVERALL * 100}% overall with no concept under{" "}
                {MIN_CONCEPT_SCORE * 100}%, and decides what happens next.
              </p>
              <div className="flex flex-wrap gap-2.5">
                <Button size="md" arrow loading={busy} onClick={submit} autoFocus>
                  {busy ? "Grading…" : "Submit now"}
                </Button>
                <Button size="md" variant="outline" disabled={busy} onClick={() => setConfirming(false)}>
                  Keep reviewing
                </Button>
              </div>
            </Card>
          ) : (
            <div className="flex flex-wrap justify-between gap-3">
              <Button variant="outline" size="md" icon={I.ArrowLeft} onClick={() => jump(n - 1)}>
                Back to questions
              </Button>
              {left > 0 ? (
                <Button size="md" onClick={() => jump(questions.findIndex((x) => answers[x.id] === undefined))}>
                  Go to first unanswered
                </Button>
              ) : (
                <Button arrow onClick={() => setConfirming(true)}>
                  Submit answers
                </Button>
              )}
            </div>
          )}
        </Review>
      ) : (
        <>
          <QuestionCard
            key={q.id}
            q={q}
            index={idx}
            total={n}
            tone={refresher ? "bg-peach" : pastelAt(idx)}
            headingRef={headingRef}
            chip={
              <span className="flex flex-wrap items-center gap-2">
                <QuestionChip mono>
                  {conceptName(q.concept_id)}
                  {meta.conceptId && q.concept_id !== meta.conceptId && " · prerequisite"}
                </QuestionChip>
                <Button size="sm" variant={flags.has(q.id) ? "detour" : "ghost"} icon={I.Flag} aria-pressed={flags.has(q.id)} onClick={toggleFlag}>
                  {flags.has(q.id) ? "Flagged" : "Flag for review"}
                </Button>
              </span>
            }
          >
            <OptionList q={q} value={answers[q.id]} onChange={pick} />
          </QuestionCard>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Button variant="outline" size="md" onClick={prev} disabled={idx === 0}>
              Previous
            </Button>
            <Button arrow onClick={next}>
              {idx === n - 1 ? "Review answers" : "Next"}
            </Button>
          </div>
          <p className="m-0 hidden items-center gap-1.5 text-xs text-ink-faint sm:flex">
            Shortcuts: <Kbd>1</Kbd>–<Kbd>4</Kbd> choose · <Kbd>←</Kbd> <Kbd>→</Kbd> move between questions
          </p>
        </>
      )}
    </Page>
  );
}
