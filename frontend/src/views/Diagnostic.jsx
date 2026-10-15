// Diagnostic: one question per concept, one per screen; review; then a reveal of the path the server built.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import { buildModel, clusterName, conceptName } from "../lib/graph.js";
import { hours, plural } from "../lib/format.js";
import { useDocumentTitle } from "../lib/hooks.js";
import * as I from "../ui/icons.jsx";
import { OptionList, QuestionStepper, useQuestionKeys } from "../ui/Question.jsx";
import { FocusShell } from "../ui/Shell.jsx";
import { Button, Eyebrow, InlineError, Kbd, Panel, Pill, cx } from "../ui/kit.jsx";
import { KnowledgeMap } from "./KnowledgeMap.jsx";

export function StatTile({ label, value, sub, tone = "ink" }) {
  const color = { ink: "text-ink-950", mastery: "text-mastery-700", signal: "text-signal-700", detour: "text-detour-700", danger: "text-danger-600" }[tone];
  return (
    <div className="rounded-2xl border border-ink-200/80 bg-white p-4 shadow-panel">
      <p className="text-[12px] text-ink-500">{label}</p>
      <p className={cx("mt-1 font-display text-3xl tabular-nums", color)}>{value}</p>
      {sub && <p className="mt-0.5 text-[12px] text-ink-500">{sub}</p>}
    </div>
  );
}

export function Reveal({ goal, result, onDone }) {
  const model = useMemo(() => buildModel(result.path), [result.path]);
  const total = Object.keys(result.confidences).length;
  const known = Object.values(result.confidences).filter((c) => c >= 1).length;
  const { pacing } = result.path;
  const behind = pacing.status === "behind";
  return (
    <div className="mx-auto max-w-5xl animate-rise space-y-8">
      <div>
        <Eyebrow className="text-mastery-700">Path ready</Eyebrow>
        <h1 className="mt-2 font-display text-4xl tracking-tight text-ink-950 sm:text-5xl">Your {goal.cluster_name} path is ready.</h1>
        <p className="mt-3 max-w-2xl text-[16px] leading-relaxed text-ink-600">
          The diagnostic recognised {known} of {total} concepts. Those are marked known and skipped; you'll study the other{" "}
          {plural(result.path.items.length, "module")}, in prerequisite order.
        </p>
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile label="Recognised" value={`${known}/${total}`} sub="skipped from your path" tone="mastery" />
        <StatTile label="Modules to study" value={result.path.items.length} sub="one per remaining concept" tone="signal" />
        <StatTile label="Estimated effort" value={hours(pacing.hours_needed)} sub={`${hours(pacing.hours_available)} available`} />
        <StatTile label="Pace" value={behind ? "Behind" : "On track"} sub={`for ${goal.deadline}`} tone={behind ? "danger" : "mastery"} />
      </div>
      <KnowledgeMap model={model} inspector={false} label="Your knowledge map after the diagnostic" className="h-[60dvh] min-h-[420px] sm:h-[620px]" />
      <div className="flex justify-end">
        <Button size="lg" iconRight={I.ArrowRight} onClick={() => onDone(goal.id)} autoFocus>
          Open my dashboard
        </Button>
      </div>
    </div>
  );
}

export default function Diagnostic({ goal, questions, onDone, onExit }) {
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState({});
  const [phase, setPhase] = useState("answer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const headingRef = useRef(null);
  const n = questions.length;
  const q = questions[idx];
  const answered = Object.keys(answers).length;
  useDocumentTitle(`Diagnostic · ${goal.cluster_name} · AdaptiveAI`);

  const pick = useCallback((i) => setAnswers((a) => ({ ...a, [questions[idx].id]: i })), [idx, questions]);
  const next = useCallback(() => (idx < n - 1 ? setIdx((i) => i + 1) : setPhase("review")), [idx, n]);
  const prev = useCallback(() => setIdx((i) => Math.max(0, i - 1)), []);
  useQuestionKeys({ count: q?.options.length ?? 0, onPick: pick, onNext: next, onPrev: prev, enabled: phase === "answer" });
  useEffect(() => {
    if (phase === "answer") headingRef.current?.focus({ preventScroll: true });
  }, [idx, phase]);

  function skip() {
    setAnswers((a) => {
      const c = { ...a };
      delete c[q.id];
      return c;
    });
    next();
  }

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.submitDiagnostic(goal.id, answers));
      setPhase("reveal");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <FocusShell
      crumbs={["New goal", goal.cluster_name, "Diagnostic"]}
      onExit={phase === "reveal" ? () => onDone(goal.id) : onExit}
      exitLabel={phase === "reveal" ? "Dashboard" : "Goals"}
      exitConfirm={phase === "reveal" ? undefined : "Leave? This diagnostic can't be resumed later."}
      right={phase !== "reveal" && <span className="text-[13px] tabular-nums text-ink-500">{answered}/{n} answered</span>}
    >
      {phase === "reveal" ? (
        <Reveal goal={goal} result={result} onDone={onDone} />
      ) : phase === "review" ? (
        <div className="mx-auto max-w-3xl animate-rise">
          <Panel className="p-6 sm:p-8">
            <Eyebrow>Review</Eyebrow>
            <h1 className="mt-1 font-display text-3xl text-ink-950">Ready to build your path?</h1>
            <p className="mt-2 text-[15px] leading-relaxed text-ink-600">
              {answered} of {n} answered. Skipped questions count as “not known yet”, so those concepts stay on your path. That's the honest choice
              if you were unsure.
            </p>
            <ul className="mt-6 divide-y divide-ink-100">
              {questions.map((x, i) => (
                <li key={x.id} className="flex items-center gap-3 py-3">
                  <span className="w-6 font-mono text-[12px] text-ink-400">{String(i + 1).padStart(2, "0")}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[14px] font-medium text-ink-900">{conceptName(x.concept_id)}</span>
                    <span className="block text-[12px] text-ink-500">{clusterName(x.concept_id)}</span>
                  </span>
                  {answers[x.id] !== undefined ? (
                    <Pill tone="signal" icon={I.Check}>
                      Answered
                    </Pill>
                  ) : (
                    <Pill>Skipped</Pill>
                  )}
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={`Edit question ${i + 1}`}
                    onClick={() => {
                      setIdx(i);
                      setPhase("answer");
                    }}
                  >
                    Edit
                  </Button>
                </li>
              ))}
            </ul>
            {error && (
              <div className="mt-5">
                <InlineError error={error} />
              </div>
            )}
            <div className="mt-6 flex flex-wrap justify-between gap-3">
              <Button variant="secondary" icon={I.ArrowLeft} onClick={() => setPhase("answer")}>
                Back to questions
              </Button>
              <Button size="lg" iconRight={I.ArrowRight} loading={busy} onClick={submit}>
                {busy ? "Building your path…" : "Build my path"}
              </Button>
            </div>
          </Panel>
        </div>
      ) : (
        <div className="mx-auto max-w-3xl">
          {idx === 0 && answered === 0 && (
            <div className="mb-8 flex gap-3 rounded-2xl border border-signal-200 bg-signal-50/70 p-4 text-[14px] leading-relaxed text-ink-700">
              <I.Info className="mt-0.5 size-5 shrink-0 text-signal-600" />
              <p>
                One question per concept in <strong className="font-semibold">{goal.cluster_name}</strong> and its prerequisites. Concepts you answer
                correctly are skipped from your path. Unsure? Skip it: a guess can hide a gap.
              </p>
            </div>
          )}
          <div className="mb-8">
            <div className="mb-1 flex items-center justify-between text-[13px]">
              <Eyebrow>Diagnostic</Eyebrow>
              <span className="tabular-nums text-ink-500">
                Question {idx + 1} of {n}
              </span>
            </div>
            <QuestionStepper total={n} current={idx} answered={(i) => answers[questions[i].id] !== undefined} onJump={setIdx} label="Diagnostic questions" />
          </div>
          <div key={q.id} className="animate-rise">
            <div className="flex flex-wrap items-center gap-2">
              <Pill tone="signal" icon={I.Book}>
                {conceptName(q.concept_id)}
              </Pill>
              <span className="text-[12px] text-ink-500">{clusterName(q.concept_id)}</span>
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
            <Button variant="ghost" onClick={skip}>
              {answers[q.id] === undefined ? "Not sure, skip" : "Clear and skip"}
            </Button>
            <Button className="ml-auto" iconRight={I.ArrowRight} onClick={next} disabled={answers[q.id] === undefined}>
              {idx === n - 1 ? "Review answers" : "Next"}
            </Button>
          </div>
          <p className="mt-6 hidden items-center gap-1.5 text-[12px] text-ink-400 sm:flex">
            Shortcuts: <Kbd>1</Kbd>–<Kbd>4</Kbd> choose · <Kbd>←</Kbd> <Kbd>→</Kbd> move between questions
          </p>
        </div>
      )}
    </FocusShell>
  );
}
