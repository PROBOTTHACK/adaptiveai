// Module assessment: one question per screen, navigator with answered/flagged states, review, in-page confirm.
// Answers stay local until submit; correctness is only known from the server's response.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { CONFIRMED_KINDS, clearDraft, draftFor, makeDraft, saveDraft, sessionStore } from "../lib/draft.js";
import { conceptName } from "../lib/graph.js";
import { useDocumentTitle } from "../lib/hooks.js";
import { MIN_CONCEPT_SCORE, PASS_OVERALL } from "../lib/rules.js";
import { SUBMIT_TIMEOUT_MS, createSubmitter } from "../lib/submission.js";
import * as I from "../ui/icons.jsx";
import { OptionList, QuestionStepper, useQuestionKeys } from "../ui/Question.jsx";
import { FocusShell } from "../ui/Shell.jsx";
import { Button, Eyebrow, Kbd, Panel, Pill, cx, focusRing } from "../ui/kit.jsx";

function Navigator({ questions, idx, answers, flags, onJump, onReview, own }) {
  const covers = {};
  questions.forEach((q) => (covers[q.concept_id] = (covers[q.concept_id] || 0) + 1));
  return (
    <Panel className="p-5">
      <Eyebrow>Questions</Eyebrow>
      <ol className="mt-3 grid grid-cols-5 gap-2">
        {questions.map((q, i) => {
          const done = answers[q.id] !== undefined;
          return (
            <li key={q.id}>
              <button
                type="button"
                onClick={() => onJump(i)}
                aria-current={i === idx ? "step" : undefined}
                aria-label={`Question ${i + 1}: ${done ? "answered" : "not answered"}${flags.has(q.id) ? ", flagged" : ""}`}
                className={cx(
                  "relative grid aspect-square w-full place-items-center rounded-xl font-mono text-[13px] font-medium transition-[background-color,box-shadow] duration-150",
                  done ? "bg-signal-600 text-white hover:bg-signal-700" : "bg-white text-ink-700 ring-1 ring-inset ring-ink-200 hover:ring-ink-300",
                  i === idx && "ring-2 ring-signal-400 ring-offset-2",
                  focusRing
                )}
              >
                {i + 1}
                {flags.has(q.id) && <span aria-hidden="true" className="absolute -right-1 -top-1 size-2.5 rounded-full bg-detour-400 ring-2 ring-white" />}
              </button>
            </li>
          );
        })}
      </ol>
      <ul className="mt-4 space-y-1.5 text-[11px] text-ink-500">
        <li className="flex items-center gap-2">
          <span aria-hidden="true" className="size-2.5 rounded bg-signal-600" /> Answered
        </li>
        <li className="flex items-center gap-2">
          <span aria-hidden="true" className="size-2.5 rounded ring-1 ring-inset ring-ink-300" /> Not answered
        </li>
        <li className="flex items-center gap-2">
          <span aria-hidden="true" className="size-2.5 rounded-full bg-detour-400" /> Flagged for review
        </li>
      </ul>
      <div className="mt-5 border-t border-ink-100 pt-4">
        <p className="text-[11px] font-medium uppercase tracking-wider text-ink-400">Covers</p>
        <ul className="mt-2 space-y-1 text-[13px]">
          {Object.entries(covers).map(([c, k]) => (
            <li key={c} className="flex justify-between gap-2">
              <span className="truncate text-ink-700">
                {conceptName(c)}
                {c !== own && <span className="text-ink-400"> · prerequisite</span>}
              </span>
              <span className="tabular-nums text-ink-500">×{k}</span>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-[12px] leading-relaxed text-ink-500">
          Pass with {PASS_OVERALL * 100}% overall and no concept under {MIN_CONCEPT_SCORE * 100}%.
        </p>
      </div>
      <Button className="mt-5 w-full" variant="secondary" onClick={onReview}>
        Review &amp; submit
      </Button>
    </Panel>
  );
}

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
    stale: { title: "This attempt can't be submitted any more", body: `${failure.message}. Go back to the lesson and start a new assessment.` },
    rejected: { title: "The server rejected the submission", body: `${failure.message}. Nothing was graded.` },
  }[failure.kind];
  return (
    <div role="alert" className="mt-6 rounded-2xl border border-danger-100 bg-danger-50/70 p-5">
      <p className="flex items-center gap-2 font-semibold text-ink-900">
        <I.Alert className="size-4 shrink-0 text-danger-600" />
        {copy.title}
      </p>
      <p className="mt-1 text-[14px] leading-relaxed text-ink-600">{copy.body}</p>
      <div className="mt-4 flex flex-wrap gap-3">
        {failure.kind === "uncertain" && (
          <Button icon={I.Refresh} loading={busy} onClick={onCheckAgain}>
            {busy ? "Checking…" : "Check again"}
          </Button>
        )}
        {(failure.kind === "uncertain" || failure.kind === "already_graded") && (
          <Button variant={failure.kind === "already_graded" ? "primary" : "secondary"} disabled={busy} onClick={onDashboard}>
            Open dashboard
          </Button>
        )}
        {failure.kind === "stale" && <Button onClick={onLesson}>Back to lesson</Button>}
        {failure.kind === "rejected" && (
          <Button variant="secondary" onClick={onBack}>
            Back to review
          </Button>
        )}
      </div>
    </div>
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
  const answered = Object.keys(answers).length;
  const left = n - answered;
  useDocumentTitle(`Assessment · ${meta.title ?? "Module"} · AdaptiveAI`);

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
  const leave = () => {
    dropDraft();
    onExit();
  };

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

  return (
    <FocusShell
      crumbs={[meta.refresherFor ? "Refresher" : "Module", meta.title ?? "Assessment", "Assessment"]}
      onExit={leave}
      exitLabel="Lesson"
      exitConfirm="Leave the assessment? Your selected answers will be discarded."
      right={
        <span className="text-[13px] tabular-nums text-ink-500">
          {answered}/{n} answered
        </span>
      }
    >
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="mx-auto w-full max-w-3xl">
          {restored && Object.keys(restored.answers).length > 0 && (
            <p role="status" className="mb-4 flex items-center gap-2 rounded-xl border border-signal-100 bg-signal-50/70 px-4 py-2.5 text-[13px] text-ink-700">
              <I.Refresh className="size-4 shrink-0 text-signal-600" />
              Restored {Object.keys(restored.answers).length} answer{Object.keys(restored.answers).length === 1 ? "" : "s"} from before the page reloaded.
            </p>
          )}
          {phase === "review" ? (
            <Panel className="animate-rise p-6 sm:p-8">
              <Eyebrow>Review</Eyebrow>
              <h1 className="mt-1 font-display text-3xl text-ink-950">Check before you submit</h1>
              <p className="mt-2 text-[15px] text-ink-600">
                {left === 0 ? "Every question is answered." : `${left} question${left === 1 ? "" : "s"} still need an answer.`}
                {flags.size > 0 && ` ${flags.size} flagged for another look.`}
              </p>
              <ul className="mt-6 divide-y divide-ink-100">
                {questions.map((x, i) => (
                  <li key={x.id} className="flex items-center gap-3 py-3">
                    <span className="w-6 font-mono text-[12px] text-ink-400">{String(i + 1).padStart(2, "0")}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[14px] text-ink-900">{x.question}</span>
                      <span className="block text-[12px] text-ink-500">{conceptName(x.concept_id)}</span>
                    </span>
                    {flags.has(x.id) && (
                      <Pill tone="detour" icon={I.Flag}>
                        Flagged
                      </Pill>
                    )}
                    {answers[x.id] !== undefined ? (
                      <Pill tone="signal" icon={I.Check}>
                        Answered
                      </Pill>
                    ) : (
                      <Pill tone="danger">Unanswered</Pill>
                    )}
                    <Button size="sm" variant="ghost" aria-label={`Edit question ${i + 1}`} onClick={() => jump(i)}>
                      Edit
                    </Button>
                  </li>
                ))}
              </ul>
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
                <div role="alertdialog" aria-labelledby="confirm-title" className="mt-6 rounded-2xl border border-signal-200 bg-signal-50 p-5">
                  <p id="confirm-title" className="font-semibold text-ink-900">
                    Submit for grading?
                  </p>
                  <p className="mt-1 text-[14px] text-ink-600">Answers can't be changed afterwards. The server grades them and decides what happens next.</p>
                  <div className="mt-4 flex flex-wrap gap-3">
                    <Button loading={busy} onClick={submit} autoFocus>
                      {busy ? "Grading…" : "Submit now"}
                    </Button>
                    <Button variant="ghost" disabled={busy} onClick={() => setConfirming(false)}>
                      Keep reviewing
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="mt-6 flex flex-wrap justify-between gap-3">
                  <Button variant="secondary" icon={I.ArrowLeft} onClick={() => setPhase("answer")}>
                    Back to questions
                  </Button>
                  {left > 0 ? (
                    <Button onClick={() => jump(questions.findIndex((x) => answers[x.id] === undefined))}>Go to first unanswered</Button>
                  ) : (
                    <Button size="lg" iconRight={I.ArrowRight} onClick={() => setConfirming(true)}>
                      Submit answers
                    </Button>
                  )}
                </div>
              )}
            </Panel>
          ) : (
            <>
              <div className="mb-8">
                <div className="mb-1 flex items-center justify-between text-[13px]">
                  <Eyebrow>{meta.refresherFor ? `Refresher assessment · depth ${meta.depth}` : "Module assessment"}</Eyebrow>
                  <span className="tabular-nums text-ink-500">
                    Question {idx + 1} of {n}
                  </span>
                </div>
                <QuestionStepper
                  total={n}
                  current={idx}
                  answered={(i) => answers[questions[i].id] !== undefined}
                  flagged={(i) => flags.has(questions[i].id)}
                  onJump={jump}
                  label="Assessment questions"
                />
              </div>
              <div key={q.id} className="animate-rise">
                <div className="flex flex-wrap items-center gap-2">
                  <Pill tone={q.concept_id === meta.conceptId ? "signal" : "ink"} icon={I.Book}>
                    {conceptName(q.concept_id)}
                  </Pill>
                  {meta.conceptId && q.concept_id !== meta.conceptId && <span className="text-[12px] text-ink-500">Prerequisite check</span>}
                  <button
                    type="button"
                    aria-pressed={flags.has(q.id)}
                    onClick={toggleFlag}
                    className={cx(
                      "ml-auto inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[12px] font-medium transition-colors",
                      flags.has(q.id) ? "bg-detour-100 text-detour-800" : "text-ink-500 hover:bg-ink-100 hover:text-ink-800",
                      focusRing
                    )}
                  >
                    <I.Flag className="size-3.5" />
                    {flags.has(q.id) ? "Flagged" : "Flag for review"}
                  </button>
                </div>
                <h1
                  id={`${q.id}-prompt`}
                  ref={headingRef}
                  tabIndex={-1}
                  className="mt-4 font-display text-2xl leading-snug text-ink-950 outline-none sm:text-[1.9rem]"
                >
                  {q.question}
                </h1>
                <div className="mt-8">
                  <OptionList q={q} value={answers[q.id]} onChange={pick} />
                </div>
              </div>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Button variant="secondary" icon={I.ArrowLeft} onClick={prev} disabled={idx === 0}>
                  Back
                </Button>
                <Button className="ml-auto" iconRight={I.ArrowRight} onClick={next}>
                  {idx === n - 1 ? "Review answers" : "Next"}
                </Button>
              </div>
              <p className="mt-6 hidden items-center gap-1.5 text-[12px] text-ink-400 sm:flex">
                Shortcuts: <Kbd>1</Kbd>–<Kbd>4</Kbd> choose · <Kbd>←</Kbd> <Kbd>→</Kbd> move between questions
              </p>
            </>
          )}
        </div>
        <aside aria-label="Assessment navigator" className="lg:sticky lg:top-24 lg:self-start">
          <Navigator
            questions={questions}
            idx={phase === "answer" ? idx : -1}
            answers={answers}
            flags={flags}
            onJump={jump}
            onReview={() => setPhase("review")}
            own={meta.conceptId}
          />
        </aside>
      </div>
    </FocusShell>
  );
}
