// Placement diagnostic: one question per concept on a pastel card; "Finish" submits, then a summary of what was skipped.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { conceptName } from "../lib/graph.js";
import { hours, plural } from "../lib/format.js";
import { useDocumentTitle, useNavGuard } from "../lib/hooks.js";
import * as I from "../ui/icons.jsx";
import { OptionList, QuestionCard, QuestionChip, useQuestionKeys } from "../ui/Question.jsx";
import { Button, Callout, Card, Chip, Heading, IconDisc, InlineError, Kbd, Segments, conceptLook, cx } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";

function Summary({ goal, result, onDone, onDashboard }) {
  const conf = result.confidences;
  const ids = Object.keys(conf);
  const known = ids.filter((id) => conf[id] >= 1).length;
  const { pacing, items } = result.path;
  const behind = pacing.status === "behind";
  return (
    <Page width="narrow">
      <Card tone="lilac" radius="hero" pad="lg" className="flex flex-col gap-2.5">
        <p className="m-0 font-bold">Placement complete · {goal.cluster_name}</p>
        <Heading as="h1" size="lg">
          You can skip {known} of {ids.length} concepts.
        </Heading>
        <p className="m-0 max-w-[560px] text-ink-soft">
          Skipped concepts stay on your map. If a later quiz shows a gap in one, your path detours back to it.
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          <Chip tone="glass">{plural(items.length, "module")} to study</Chip>
          <Chip tone="glass">≈ {hours(pacing.hours_needed)} of work</Chip>
          <Chip tone={behind ? "detourSoft" : "mastery"} icon={behind ? I.Alert : I.Check}>
            {behind ? "Behind for the deadline" : "On track for the deadline"}
          </Chip>
        </div>
      </Card>
      <ul className="m-0 grid list-none grid-cols-[repeat(auto-fit,minmax(min(220px,100%),1fr))] gap-2.5 p-0">
        {ids.map((id) => {
          const ok = conf[id] >= 1;
          const look = conceptLook(id);
          return (
            <Card as="li" key={id} radius="tile" pad="none" className="flex items-center gap-3 px-4 py-3.5">
              <IconDisc icon={look.icon} className={cx(ok ? "bg-lilac" : look.fill, "text-ink")} />
              <span className="min-w-0 flex-1">
                <span className="block text-[15px] font-bold">{conceptName(id)}</span>
                <span className={cx("block text-[13px] font-semibold", ok ? "text-known-deep" : "text-ink-soft")}>
                  {ok ? "Skip · tested out" : "On your path"}
                </span>
              </span>
            </Card>
          );
        })}
      </ul>
      <div className="flex flex-wrap gap-2.5">
        <Button arrow autoFocus onClick={() => onDone(goal.id)}>
          See my path
        </Button>
        <Button variant="outline" onClick={() => onDashboard(goal.id)}>
          Open dashboard
        </Button>
      </div>
    </Page>
  );
}

export default function Diagnostic({ goal, questions, onDone, onDashboard }) {
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const headingRef = useRef(null);
  const n = questions.length;
  const q = questions[idx];
  const last = idx === n - 1;
  useDocumentTitle(`Diagnostic · ${goal.cluster_name} · Adaptive AI`);
  useNavGuard(result ? null : "Leave the diagnostic? It can't be resumed later.");

  const pick = useCallback((i) => setAnswers((a) => ({ ...a, [questions[idx].id]: i })), [idx, questions]);
  const prev = useCallback(() => setIdx((i) => Math.max(0, i - 1)), []);

  async function submit(final) {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.submitDiagnostic(goal.id, final));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  const advance = (final = answers) => (last ? submit(final) : setIdx(idx + 1));
  const next = useCallback(() => answers[q.id] !== undefined && !last && setIdx((i) => i + 1), [answers, q, last]);
  /** "I don't know yet": no answer for this concept, so it stays on the path. */
  function skip() {
    const rest = { ...answers };
    delete rest[q.id];
    setAnswers(rest);
    advance(rest);
  }

  useQuestionKeys({ count: q?.options.length ?? 0, onPick: pick, onNext: next, onPrev: prev, enabled: !result && !busy });
  useEffect(() => {
    if (!result) headingRef.current?.focus({ preventScroll: true });
  }, [idx, result]);

  if (result) return <Summary goal={goal} result={result} onDone={onDone} onDashboard={onDashboard} />;
  const answered = answers[q.id] !== undefined;
  return (
    <Page width="narrow">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="m-0 font-bold">Placement diagnostic · {goal.cluster_name}</p>
        <Segments
          total={n}
          current={idx}
          isDone={(i) => answers[questions[i].id] !== undefined}
          onJump={setIdx}
          label={`Question ${idx + 1} of ${n}`}
        />
      </div>
      {idx === 0 && Object.keys(answers).length === 0 && (
        <Callout tone="accent">
          One question per concept in <strong>{goal.cluster_name}</strong> and its prerequisites. Concepts you answer correctly are skipped. Unsure?
          Choose “I don't know yet”: a guess can hide a gap.
        </Callout>
      )}
      <QuestionCard key={q.id} q={q} index={idx} total={n} headingRef={headingRef} chip={<QuestionChip>{conceptName(q.concept_id)}</QuestionChip>}>
        <OptionList q={q} value={answers[q.id]} onChange={pick} columns disabled={busy} />
      </QuestionCard>
      <InlineError error={error} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="md" onClick={skip} disabled={busy}>
            I don't know yet
          </Button>
          {idx > 0 && (
            <Button variant="ghost" size="md" icon={I.ArrowLeft} onClick={prev} disabled={busy}>
              Back
            </Button>
          )}
        </div>
        <Button arrow loading={busy} disabled={!answered} onClick={() => advance()}>
          {busy ? "Building your path…" : last ? "Finish" : "Next"}
        </Button>
      </div>
      <p className="m-0 hidden items-center gap-1.5 text-xs text-ink-faint sm:flex">
        Shortcuts: <Kbd>1</Kbd>–<Kbd>4</Kbd> choose · <Kbd>←</Kbd> <Kbd>→</Kbd> move between questions
      </p>
    </Page>
  );
}
