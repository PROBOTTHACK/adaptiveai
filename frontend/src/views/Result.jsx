// Assessment result: score, per-concept performance against the thresholds, why a refresher opened, the next action.
import { useContext, useMemo, useState } from "react";
import { api } from "../api.js";
import { actionInBranch, buildModel, conceptName, prereqs } from "../lib/graph.js";
import { pct } from "../lib/format.js";
import { AppContext, useDocumentTitle, useLoad } from "../lib/hooks.js";
import { MAX_DEPTH, MIN_CONCEPT_SCORE, PASS_OVERALL } from "../lib/rules.js";
import * as I from "../ui/icons.jsx";
import { FocusShell } from "../ui/Shell.jsx";
import { Button, Eyebrow, InlineError, Meter, Panel, Pill, ProgressRing, Skeleton, cx } from "../ui/kit.jsx";
import { CredentialActions, CredentialCard } from "./Credential.jsx";

const TONE = {
  mastery: { box: "border-mastery-200 bg-[linear-gradient(100deg,var(--color-mastery-50),#fff_75%)]", icon: "bg-mastery-500 text-white", eyebrow: "text-mastery-700" },
  signal: { box: "border-signal-200 bg-[linear-gradient(100deg,var(--color-signal-50),#fff_75%)]", icon: "bg-signal-600 text-white", eyebrow: "text-signal-700" },
  detour: { box: "border-detour-300 bg-[linear-gradient(100deg,var(--color-detour-50),#fff_75%)]", icon: "bg-detour-400 text-ink-950", eyebrow: "text-detour-700" },
  ink: { box: "border-ink-200 bg-white", icon: "bg-ink-900 text-white", eyebrow: "text-ink-500" },
};

function retryReason(result, meta) {
  const low = Object.entries(result.concept_scores).filter(([, s]) => s < MIN_CONCEPT_SCORE);
  const parts = [];
  if (result.overall < PASS_OVERALL) parts.push(`overall ${pct(result.overall)} is below ${PASS_OVERALL * 100}%`);
  if (low.length) parts.push(`${low.map(([c]) => conceptName(c)).join(", ")} scored under ${MIN_CONCEPT_SCORE * 100}%`);
  const weakPrereq = low.some(([c]) => prereqs(meta.conceptId).includes(c));
  const why =
    weakPrereq && meta.depth >= MAX_DEPTH
      ? ` Refreshers nest at most ${MAX_DEPTH} levels deep, so this one is retried directly.`
      : weakPrereq
        ? " That prerequisite was already passed on this path, so no new refresher was needed."
        : " No prerequisite gap was found, so the fix is another pass at this module.";
  return `Not passed: ${parts.join(" and ") || "the pass rule wasn't met"}.${why}`;
}

function ForkDiagram({ parentTitle, gaps, depth }) {
  return (
    <div className="mt-5 flex flex-wrap items-center gap-2 text-[12px] font-medium" aria-hidden="true">
      <span className="inline-flex items-center gap-1.5 rounded-full bg-[repeating-linear-gradient(135deg,var(--color-detour-100)_0_6px,#fff_6px_12px)] px-3 py-1.5 text-detour-800 ring-1 ring-inset ring-detour-300">
        <I.Pause className="size-3.5" />
        {parentTitle}
      </span>
      <span className="inline-flex items-center gap-1 text-detour-600">
        <I.Branch className="size-4" />
        <span className="font-mono text-[10px]">d{depth}</span>
      </span>
      {gaps.map((g) => (
        <span key={g} className="inline-flex items-center gap-1.5 rounded-full border border-dashed border-detour-400 bg-white px-3 py-1.5 text-ink-800">
          {g}
        </span>
      ))}
      <I.Merge className="size-4 text-detour-600" />
      <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1.5 text-ink-800 ring-1 ring-inset ring-ink-200">
        <I.Play className="size-3" />
        {parentTitle}
      </span>
    </div>
  );
}

export default function Result({ goalId, itemId, result, attempt, meta = {}, onOpenItem, onDashboard, onCredentials, onRetake }) {
  const { user } = useContext(AppContext);
  const ctx = useLoad(() => api.path(goalId), [goalId]);
  const model = useMemo(() => (ctx.data ? buildModel(ctx.data) : null), [ctx.data]);
  const [retaking, setRetaking] = useState(false);
  const [retakeError, setRetakeError] = useState(null);
  useDocumentTitle(`Result · ${meta.title ?? "Assessment"} · AdaptiveAI`);

  const byId = Object.fromEntries(attempt.questions.map((q) => [q.id, q]));
  const tally = {};
  result.per_question.forEach((p) => {
    const t = (tally[p.concept_id] ||= { asked: 0, correct: 0 });
    t.asked += 1;
    t.correct += p.correct ? 1 : 0;
  });
  const concepts = Object.keys(result.concept_scores).sort((a, b) => (a === meta.conceptId ? -1 : b === meta.conceptId ? 1 : 0));
  const branch = model?.branches.find((b) => b.id === result.branch_id) ?? null;
  const gapIds = branch
    ? [...new Set(branch.items.map((i) => i.concept_id))]
    : concepts.filter((c) => c !== meta.conceptId && result.concept_scores[c] < MIN_CONCEPT_SCORE);

  async function retake() {
    setRetaking(true);
    setRetakeError(null);
    try {
      onRetake(await api.startTest(itemId));
    } catch (e) {
      setRetakeError(e);
      setRetaking(false);
    }
  }

  let outcome;
  let primary = null;
  const secondary = [];
  switch (result.outcome) {
    case "branch_created": {
      const target = branch && actionInBranch(model, branch.id);
      outcome = {
        tone: "detour",
        icon: I.Branch,
        eyebrow: "Refresher opened",
        title: `A gap in ${gapIds.map(conceptName).join(", ")} paused this module.`,
        body: `“${meta.title}” is paused, not lost. Pass the refresher and you merge straight back into it.`,
      };
      if (target) primary = { label: `Start refresher: ${target.title}`, variant: "detour", run: () => onOpenItem(target.id) };
      break;
    }
    case "merged": {
      const parent = branch && model.itemById[branch.parentItem.id];
      outcome = {
        tone: "mastery",
        icon: I.Merge,
        eyebrow: "Gap closed",
        title: parent ? `Merged back into “${parent.title}”.` : "Refresher complete. Merging back.",
        body: "The refresher is passed and the module it paused is active again. Retake that module's assessment to continue.",
      };
      if (parent) {
        primary = { label: `Return to “${parent.title}”`, run: () => onOpenItem(parent.id) };
        secondary.push({ label: "See it on the route", run: () => onDashboard(parent.id) });
      }
      break;
    }
    case "goal_completed":
      outcome = {
        tone: "signal",
        icon: I.Spark,
        eyebrow: "Goal complete",
        title: "Every module on this path is passed.",
        body: result.new_certificates.length ? "Your certificate has been issued and can be verified publicly." : "Nicely done.",
      };
      if (result.new_certificates.length) primary = { label: "View credentials", icon: I.Award, run: onCredentials };
      break;
    case "retry":
      outcome = { tone: "ink", icon: I.Refresh, eyebrow: "Try again", title: "Not passed yet.", body: retryReason(result, meta) };
      primary = { label: "Review the lesson", icon: I.Book, run: () => onOpenItem(itemId) };
      break;
    default: {
      const next = model?.resume;
      outcome = {
        tone: "mastery",
        icon: I.Check,
        eyebrow: "Passed",
        title: meta.kind === "branch" ? "Passed. The next refresher module is unlocked." : "Passed. The next module is unlocked.",
        body: "Mastery for this concept is recorded on your knowledge map.",
      };
      if (next) primary = { label: `Next: ${next.title}`, run: () => onOpenItem(next.id) };
    }
  }
  const tone = TONE[outcome.tone];
  // After a merge, going home highlights the module the refresher returned to.
  const home = () => onDashboard(result.outcome === "merged" && branch ? branch.parentItem.id : undefined);
  const needsModel = ["branch_created", "merged", "advance"].includes(result.outcome);

  return (
    <FocusShell crumbs={[meta.refresherFor ? "Refresher" : "Module", meta.title ?? "Assessment", "Result"]} onExit={home} exitLabel="Dashboard">
      <div className="mx-auto max-w-5xl animate-rise space-y-6">
        <div className="grid gap-6 lg:grid-cols-[300px_minmax(0,1fr)]">
          <Panel className="flex flex-col items-center justify-center p-6 text-center">
            <ProgressRing
              value={result.overall * 100}
              size={156}
              stroke={12}
              tone={result.passed ? "mastery" : "danger"}
              label={`Overall score ${pct(result.overall)}, ${result.passed ? "passed" : "not passed"}`}
            >
              <span>
                <span className="block font-display text-4xl tabular-nums text-ink-950">{pct(result.overall)}</span>
                <span className="mt-1 block text-[11px] uppercase tracking-wider text-ink-500">overall</span>
              </span>
            </ProgressRing>
            <Pill className="mt-4" tone={result.passed ? "mastery" : "danger"} icon={result.passed ? I.Check : I.X}>
              {result.passed ? "Passed" : "Not passed"}
            </Pill>
            <p className="mt-3 text-[12px] text-ink-500">
              {result.per_question.filter((p) => p.correct).length} of {result.per_question.length} correct · pass mark {PASS_OVERALL * 100}%
            </p>
          </Panel>

          <section aria-labelledby="outcome-title" className={cx("flex flex-col rounded-2xl border p-6 shadow-panel sm:p-8", tone.box)}>
            <div className="flex items-start gap-4">
              <span className={cx("grid size-11 shrink-0 place-items-center rounded-xl", tone.icon)}>
                <outcome.icon className="size-5" />
              </span>
              <div className="min-w-0">
                <Eyebrow className={tone.eyebrow}>{outcome.eyebrow}</Eyebrow>
                <h1 id="outcome-title" className="mt-1 font-display text-2xl leading-snug text-ink-950 sm:text-3xl">
                  {outcome.title}
                </h1>
                <p className="mt-2 text-[15px] leading-relaxed text-ink-600">{outcome.body}</p>
              </div>
            </div>
            {result.outcome === "branch_created" && <ForkDiagram parentTitle={meta.title} gaps={gapIds.map(conceptName)} depth={branch?.depth ?? (meta.depth ?? 0) + 1} />}
            <div className="mt-auto flex flex-wrap gap-3 pt-6">
              {needsModel && !model && !ctx.error ? (
                <Skeleton className="h-11 w-56 rounded-xl" />
              ) : (
                primary && (
                  <Button size="lg" variant={primary.variant ?? "primary"} icon={primary.icon} iconRight={primary.icon ? undefined : I.ArrowRight} onClick={primary.run}>
                    {primary.label}
                  </Button>
                )
              )}
              {result.outcome === "retry" && (
                <Button size="lg" variant="secondary" icon={I.Refresh} loading={retaking} onClick={retake}>
                  Retake now
                </Button>
              )}
              {secondary.map((s) => (
                <Button key={s.label} size="lg" variant="secondary" onClick={s.run}>
                  {s.label}
                </Button>
              ))}
              <Button size="lg" variant="ghost" onClick={home}>
                Back to dashboard
              </Button>
            </div>
            {retakeError && (
              <div className="mt-3">
                <InlineError error={retakeError} />
              </div>
            )}
          </section>
        </div>

        {result.outcome === "branch_created" && (
          <Panel className="p-6 sm:p-8">
            <Eyebrow className="text-detour-700">Why a refresher was created</Eyebrow>
            <ol className="mt-4 space-y-4">
              {gapIds.map((g) => (
                <li key={g} className="flex gap-3">
                  <span className="grid size-7 shrink-0 place-items-center rounded-full bg-danger-50 font-mono text-[12px] text-danger-700">1</span>
                  <p className="pt-0.5 text-[15px] text-ink-700">
                    <strong className="font-semibold text-ink-900">{conceptName(g)}</strong> scored {tally[g]?.correct ?? 0}/{tally[g]?.asked ?? 0} (
                    {pct(result.concept_scores[g] ?? 0)}), below the {MIN_CONCEPT_SCORE * 100}% minimum for any concept.
                  </p>
                </li>
              ))}
              <li className="flex gap-3">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-ink-100 font-mono text-[12px] text-ink-700">2</span>
                <p className="pt-0.5 text-[15px] text-ink-700">
                  {gapIds.length === 1 ? "It is a prerequisite" : "Each is a prerequisite"} of <strong className="font-semibold text-ink-900">{conceptName(meta.conceptId)}</strong>,
                  so continuing without it would build on a gap.
                </p>
              </li>
              <li className="flex gap-3">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-detour-100 font-mono text-[12px] text-detour-800">3</span>
                <p className="pt-0.5 text-[15px] text-ink-700">
                  “{meta.title}” is paused and a depth-{branch?.depth ?? (meta.depth ?? 0) + 1} refresher was opened
                  {branch ? `: ${branch.items.map((i) => i.title).join(", ")}` : ""}. Passing it merges you back into “{meta.title}”.
                </p>
              </li>
            </ol>
          </Panel>
        )}

        <Panel className="p-6 sm:p-8">
          <Eyebrow>Performance by concept</Eyebrow>
          <ul className="mt-5 space-y-6">
            {concepts.map((c) => {
              const s = result.concept_scores[c];
              const t = tally[c] ?? { asked: 0, correct: 0 };
              return (
                <li key={c}>
                  <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                    <span className="text-[14px] font-medium text-ink-900">
                      {result.concept_names?.[c] ?? conceptName(c)}
                      <span className="ml-2 text-[12px] font-normal text-ink-500">{c === meta.conceptId ? "this module" : "prerequisite"}</span>
                      {gapIds.includes(c) && result.outcome === "branch_created" && (
                        <Pill className="ml-2" tone="detour" icon={I.Branch}>
                          gap
                        </Pill>
                      )}
                    </span>
                    <span className="text-[13px] tabular-nums text-ink-600">
                      {t.correct}/{t.asked} · {pct(s)}
                    </span>
                  </div>
                  <Meter
                    value={s}
                    tone={s >= PASS_OVERALL ? "mastery" : s >= MIN_CONCEPT_SCORE ? "signal" : "danger"}
                    markers={[
                      { at: MIN_CONCEPT_SCORE, label: `${MIN_CONCEPT_SCORE * 100}%` },
                      { at: PASS_OVERALL, label: `${PASS_OVERALL * 100}%` },
                    ]}
                    label={`${conceptName(c)} score`}
                  />
                </li>
              );
            })}
          </ul>
          <p className="mt-6 text-[12px] text-ink-400">
            Scores and next steps come from the server. Markers show the {MIN_CONCEPT_SCORE * 100}% per-concept minimum and the {PASS_OVERALL * 100}% pass mark.
          </p>
        </Panel>

        {result.new_certificates.length > 0 && (
          <section aria-label="New credentials" className="space-y-4">
            {result.new_certificates.map((c) => (
              <div key={c.public_id} className="space-y-4">
                <CredentialCard cert={c} holder={user?.name} />
                <CredentialActions cert={c} />
              </div>
            ))}
          </section>
        )}

        <Panel className="p-6 sm:p-8">
          <Eyebrow>Answers and explanations</Eyebrow>
          <ol className="mt-4 space-y-3">
            {result.per_question.map((p, i) => {
              const q = byId[p.question_id];
              return (
                <li key={p.question_id}>
                  <details open={!p.correct} className="group rounded-xl border border-ink-200 bg-white open:shadow-panel">
                    <summary className="flex cursor-pointer list-none items-start gap-3 rounded-xl p-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-500 [&::-webkit-details-marker]:hidden">
                      <span className={cx("grid size-7 shrink-0 place-items-center rounded-full", p.correct ? "bg-mastery-100 text-mastery-700" : "bg-danger-50 text-danger-600")}>
                        {p.correct ? <I.Check className="size-4" /> : <I.X className="size-4" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-[12px] text-ink-500">
                          Question {i + 1} · {conceptName(p.concept_id)} · {p.correct ? "correct" : "incorrect"}
                        </span>
                        <span className="mt-0.5 block text-[15px] font-medium text-ink-900">{q?.question}</span>
                      </span>
                      <I.ChevronDown className="mt-1 size-4 shrink-0 text-ink-400 transition-transform group-open:rotate-180" />
                    </summary>
                    <div className="space-y-2 border-t border-ink-100 px-4 pb-4 pl-14 pt-3 text-[14px]">
                      {q && !p.correct && (
                        <p className="text-danger-700">
                          <span className="font-medium">Your answer:</span> {p.chosen == null ? "(no answer)" : q.options[p.chosen]}
                        </p>
                      )}
                      {q && (
                        <p className="text-mastery-700">
                          <span className="font-medium">Correct answer:</span> {q.options[p.correct_index]}
                        </p>
                      )}
                      <p className="leading-relaxed text-ink-600">{p.explanation}</p>
                    </div>
                  </details>
                </li>
              );
            })}
          </ol>
        </Panel>
      </div>
    </FocusShell>
  );
}
