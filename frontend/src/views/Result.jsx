// Quiz result: score hero, the detour card when a refresher opened, next actions, why a refresher opened,
// per-concept performance against the thresholds, new certificates and every answer with its explanation.
import { useContext, useMemo, useState } from "react";
import { api } from "../api.js";
import { actionInBranch, buildModel, conceptName, prereqs } from "../lib/graph.js";
import { pct } from "../lib/format.js";
import { AppContext, useDocumentTitle, useLoad } from "../lib/hooks.js";
import { MAX_DEPTH, MIN_CONCEPT_SCORE, PASS_OVERALL } from "../lib/rules.js";
import { DetourArt } from "../ui/art.jsx";
import * as I from "../ui/icons.jsx";
import { Button, Card, Chip, ConicRing, Heading, IconDisc, InlineError, Kicker, Meter, Skeleton, Steps } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";
import { CertificateActions, CertificateCard } from "./Credential.jsx";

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

/** Headline, sub line and the actions for each engine outcome. */
function outcomeOf(result, meta, model, branch, gapIds, nav) {
  switch (result.outcome) {
    case "branch_created":
      return {
        headline: "Not yet, but we found why.",
        sub: "Below the pass mark. Instead of repeating the same lesson, we traced your misses to their source.",
      };
    case "merged": {
      const parent = branch && model.itemById[branch.parentItem.id];
      return {
        headline: "Detour done!",
        sub: parent ? `Gap closed. You've merged back into “${parent.title}”. Retake its quiz to continue.` : "Gap closed. Merging back.",
        primary: parent && { label: `Return to “${parent.title}”`, run: () => nav.openItem(parent.id) },
        secondary: parent && { label: "See it on the route", run: () => nav.dashboard(parent.id) },
      };
    }
    case "goal_completed":
      return {
        headline: "Map complete!",
        sub: result.new_certificates.length ? "Every stop is done. Your certificate is waiting." : "Every module on this path is passed.",
        primary: result.new_certificates.length > 0 && { label: "View certificate", run: nav.credentials },
      };
    case "retry":
      return {
        headline: "So close. One more go?",
        sub: retryReason(result, meta),
        primary: { label: "Review the lesson", run: () => nav.openItem(nav.itemId) },
        retake: true,
      };
    default: {
      const next = model?.resume;
      return {
        headline: "Stop cleared!",
        sub: `${meta.title} is mastered. ${meta.kind === "branch" ? "The next refresher module is unlocked." : "Check your atlas to see what just unlocked."}`,
        primary: next && { label: `Next: ${next.title}`, run: () => nav.openItem(next.id) },
      };
    }
  }
}

function DetourCard({ meta, gapNames, gapMisses, misses, target, onOpenItem, onPath }) {
  return (
    <Card tone="ink" radius="hero" pad="none" className="flex flex-wrap items-center gap-6 p-[clamp(22px,4vw,36px)]">
      <DetourArt className="w-[200px] max-w-full flex-[0_1_200px]" />
      <div className="flex flex-[1_1_320px] flex-col gap-3">
        <Chip tone="detour" className="self-start">
          DETOUR UNLOCKED
        </Chip>
        <Heading as="p" size="sm">
          {gapMisses} of your {misses} {misses === 1 ? "miss" : "misses"} trace back to {gapNames.join(", ")}.
        </Heading>
        <p className="m-0 text-ink-mist">
          We paused <strong className="text-white">{meta.title}</strong> and opened a short refresher on {gapNames.join(", ")}. Pass it and you'll
          merge straight back.
        </p>
        <div className="mt-1.5 flex flex-wrap gap-2.5">
          {target && (
            <Button variant="detour" arrow onClick={() => onOpenItem(target.id)}>
              Take the detour
            </Button>
          )}
          <Button variant="outlineLight" onClick={onPath}>
            See it on the map
          </Button>
        </div>
      </div>
    </Card>
  );
}

export default function Result({ goalId, itemId, result, attempt, meta = {}, onOpenItem, onDashboard, onPath, onCredentials, onRetake }) {
  const { user } = useContext(AppContext);
  const ctx = useLoad(() => api.path(goalId), [goalId]);
  const model = useMemo(() => (ctx.data ? buildModel(ctx.data) : null), [ctx.data]);
  const [retaking, setRetaking] = useState(false);
  const [retakeError, setRetakeError] = useState(null);
  useDocumentTitle(`Result · ${meta.title ?? "Quiz"} · Adaptive AI`);

  const byId = Object.fromEntries(attempt.questions.map((q) => [q.id, q]));
  const tally = {};
  result.per_question.forEach((p) => {
    const t = (tally[p.concept_id] ||= { asked: 0, correct: 0 });
    t.asked += 1;
    t.correct += p.correct ? 1 : 0;
  });
  const correct = result.per_question.filter((p) => p.correct).length;
  const misses = result.per_question.length - correct;
  const concepts = Object.keys(result.concept_scores).sort((a, b) => (a === meta.conceptId ? -1 : b === meta.conceptId ? 1 : 0));
  const branch = model?.branches.find((b) => b.id === result.branch_id) ?? null;
  const gapIds = branch
    ? [...new Set(branch.items.map((i) => i.concept_id))]
    : concepts.filter((c) => c !== meta.conceptId && result.concept_scores[c] < MIN_CONCEPT_SCORE);
  const gapMisses = result.per_question.filter((p) => !p.correct && gapIds.includes(p.concept_id)).length;
  const depth = branch?.depth ?? (meta.depth ?? 0) + 1;
  // After a merge, going home highlights the module the refresher returned to.
  const home = () => onDashboard(result.outcome === "merged" && branch ? branch.parentItem.id : undefined);
  const out = outcomeOf(result, meta, model, branch, gapIds, { openItem: onOpenItem, dashboard: onDashboard, credentials: onCredentials, itemId });
  const good = result.passed;
  const waiting = ["branch_created", "merged", "advance"].includes(result.outcome) && !model && !ctx.error;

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

  return (
    <Page width="medium" gap="gap-[18px]">
      <Card tone={good ? "mint" : "butter"} radius="hero" pad="lg" className="flex flex-wrap items-center gap-6">
        <ConicRing
          value={result.overall}
          size={140}
          thickness={16}
          tone={good ? "accent" : "detour"}
          track="ink-wash"
          className="animate-pop"
          label={`Score ${pct(result.overall)}, ${good ? "passed" : "not passed"}`}
        >
          <span className="font-display text-4xl font-extrabold leading-none">
            {correct}/{result.per_question.length}
          </span>
          <span className="text-sm font-semibold text-ink-muted">{pct(result.overall)}</span>
        </ConicRing>
        <div className="flex flex-[1_1_320px] flex-col gap-1.5">
          <p className="m-0 font-bold text-ink-soft">
            {meta.kind === "branch" ? "Detour quiz" : "Quiz"} · {meta.title}
          </p>
          <Heading as="h1" size="lg">
            {out.headline}
          </Heading>
          <p className="m-0 max-w-[520px] text-pretty text-ink-soft">{out.sub}</p>
        </div>
      </Card>

      {result.outcome === "branch_created" &&
        (waiting ? (
          <Skeleton className="h-64 rounded-hero" />
        ) : (
          <DetourCard
            meta={meta}
            gapNames={gapIds.map(conceptName)}
            gapMisses={gapMisses}
            misses={misses}
            target={branch && actionInBranch(model, branch.id)}
            onOpenItem={onOpenItem}
            onPath={onPath}
          />
        ))}

      <div className="flex flex-wrap gap-2.5">
        {waiting && result.outcome !== "branch_created" ? (
          <Skeleton className="h-14 w-56 rounded-full" />
        ) : (
          out.primary && (
            <Button arrow onClick={out.primary.run}>
              {out.primary.label}
            </Button>
          )
        )}
        {out.retake && (
          <Button variant="outline" icon={I.Refresh} loading={retaking} onClick={retake}>
            Retake now
          </Button>
        )}
        {out.secondary && (
          <Button variant="outline" onClick={out.secondary.run}>
            {out.secondary.label}
          </Button>
        )}
        <Button variant="outline" onClick={onPath}>
          Back to map
        </Button>
        <Button variant="ghost" onClick={home}>
          Dashboard
        </Button>
      </div>
      <InlineError error={retakeError} />

      {result.outcome === "branch_created" && (
        <Card className="flex flex-col gap-4">
          <Kicker tone="detour">Why a refresher was created</Kicker>
          <Steps
            items={[
              ...gapIds.map(
                (g) =>
                  `${conceptName(g)} scored ${tally[g]?.correct ?? 0}/${tally[g]?.asked ?? 0} (${pct(result.concept_scores[g] ?? 0)}), below the ${MIN_CONCEPT_SCORE * 100}% minimum for any concept.`
              ),
              `${gapIds.length === 1 ? "It is a prerequisite" : "Each is a prerequisite"} of ${conceptName(meta.conceptId)}, so continuing without it would build on a gap.`,
              `“${meta.title}” is paused and a depth-${depth} refresher was opened${branch ? `: ${branch.items.map((i) => i.title).join(", ")}` : ""}. Passing it merges you back.`,
            ]}
          />
        </Card>
      )}

      <Card className="flex flex-col gap-5">
        <Kicker>Performance by concept</Kicker>
        {concepts.map((c) => {
          const s = result.concept_scores[c];
          const t = tally[c] ?? { asked: 0, correct: 0 };
          return (
            <div key={c}>
              <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                <span className="flex flex-wrap items-center gap-2 font-semibold">
                  {result.concept_names?.[c] ?? conceptName(c)}
                  <span className="text-[13px] font-normal text-ink-faint">{c === meta.conceptId ? "this module" : "prerequisite"}</span>
                  {gapIds.includes(c) && result.outcome === "branch_created" && (
                    <Chip size="sm" tone="detourSoft" icon={I.Branch}>
                      gap
                    </Chip>
                  )}
                </span>
                <span className="text-sm font-bold tabular-nums">
                  {t.correct}/{t.asked} · {pct(s)}
                </span>
              </div>
              <Meter
                value={s}
                tone={s >= PASS_OVERALL ? "mastery" : s >= MIN_CONCEPT_SCORE ? "accent" : "detour"}
                markers={[
                  { at: MIN_CONCEPT_SCORE, label: `${MIN_CONCEPT_SCORE * 100}%` },
                  { at: PASS_OVERALL, label: `${PASS_OVERALL * 100}%` },
                ]}
                label={`${conceptName(c)} score`}
              />
            </div>
          );
        })}
        <p className="m-0 text-xs text-ink-faint">
          Scores and next steps come from the server. Markers show the {MIN_CONCEPT_SCORE * 100}% per-concept minimum and the {PASS_OVERALL * 100}%
          pass mark.
        </p>
      </Card>

      {result.new_certificates.map((c) => (
        <section key={c.public_id} aria-label="New certificate" className="flex flex-col gap-4">
          <CertificateCard cert={c} holder={user?.name} />
          <CertificateActions cert={c} />
        </section>
      ))}

      <section aria-labelledby="answers-title" className="flex flex-col gap-2.5">
        <Heading id="answers-title" size="xs" className="mt-2">
          Your answers
        </Heading>
        {result.per_question.map((p) => {
          const q = byId[p.question_id];
          return (
            <Card key={p.question_id} radius="card" pad="none" className="flex items-start gap-3.5 px-[18px] py-4">
              <IconDisc
                icon={p.correct ? I.Check : I.X}
                size="sm"
                role="img"
                aria-label={p.correct ? "Correct" : "Incorrect"}
                className={p.correct ? "bg-accent text-white" : "bg-detour text-ink"}
              />
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <p className="m-0 font-bold">{q?.question}</p>
                {q && <p className="m-0 text-sm text-ink-faint">You said: {p.chosen == null ? "No answer" : q.options[p.chosen]}</p>}
                {q && !p.correct && <p className="m-0 text-sm font-semibold">Answer: {q.options[p.correct_index]}</p>}
                <p className="m-0 text-sm text-ink-soft">{p.explanation}</p>
              </div>
              <Chip size="sm" mono tone={!p.correct && gapIds.includes(p.concept_id) ? "peach" : "locked"}>
                {conceptName(p.concept_id)}
              </Chip>
            </Card>
          );
        })}
      </section>
    </Page>
  );
}
