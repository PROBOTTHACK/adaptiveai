// The path as a vertical route: main stops in order, refresher detours indented under the module they paused, and the
// certificate at the end. Built from GET /path items (with nested branches).
import { useEffect, useRef } from "react";
import { ACTIONABLE, STATIC_GRAPH } from "../lib/graph.js";
import { pct } from "../lib/format.js";
import { prefersReducedMotion } from "../lib/hooks.js";
import { planNote } from "../lib/plan.js";
import * as I from "../ui/icons.jsx";
import { Button, Callout, Card, Chip, EmptyState, IconDisc, STATUS, cx } from "../ui/kit.jsx";

const INDENT = 44;

/** Flatten main items and their (nested) refresher lanes in reading order. */
function stops(items, out = []) {
  for (const item of items) {
    out.push(item);
    for (const b of item.branches) stops(b.items, out);
  }
  return out;
}

function stopView(item, model) {
  const refresher = item.kind === "branch";
  const isResume = model.resume?.id === item.id;
  if (item.status === "passed")
    return { kind: "passed", sub: refresher ? "Done · merged back" : `Mastered · ${pct(model.path.mastery[item.concept_id]?.confidence ?? 1)}` };
  if (item.status === "paused") return { kind: "paused", sub: "Paused · on detour" };
  if (ACTIONABLE.includes(item.status)) {
    if (refresher)
      return { kind: "detour", sub: `Refresher · closes a gap in ${(model.graph ?? STATIC_GRAPH).name(item.concept_id)}`, ring: "border-[3px] border-dashed border-detour" };
    const merged = item.branches.some((b) => b.status === "resolved");
    return {
      kind: isResume ? "current" : item.status,
      sub: merged ? "Merged back · retake" : item.status === "in_progress" ? "Continue here" : "Up next",
      ring: "border-[3px] border-ink",
    };
  }
  return { kind: "locked", sub: "Locked" };
}

function Stop({ number, title, view, depth, last, line, highlight, actions, note }) {
  const s = STATUS[view.kind];
  const ref = useRef(null);
  useEffect(() => {
    if (highlight) ref.current?.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
  }, [highlight]);
  return (
    <li ref={ref} className="flex gap-4" style={{ paddingLeft: depth * INDENT }}>
      <div className="flex w-[52px] shrink-0 flex-col items-center">
        <IconDisc icon={s.glyph} size="xl" className={cx(s.disc, "box-border", view.ring)} />
        <span aria-hidden="true" className={cx("min-h-[22px] w-0 flex-1 border-l-4", last ? "border-transparent" : line)} />
      </div>
      <div
        className={cx(
          "flex min-w-0 flex-1 flex-wrap items-start justify-between gap-2.5 pb-[22px] pt-1",
          highlight && "rounded-tile outline-2 outline-offset-4 outline-mastery"
        )}
      >
        <div className="min-w-0">
          <p className={cx("m-0 font-display text-[13px] font-extrabold tracking-[0.06em]", depth ? "text-detour-ink" : "text-ink-faint")}>
            {number}
          </p>
          <p className="m-0 text-[17px] font-bold">{title}</p>
          <p className={cx("m-0 text-sm font-semibold", s.sub)}>{view.sub}</p>
          {note}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </li>
  );
}

export function RouteView({ model, onOpenItem, onShowOnMap, highlightItemId }) {
  const items = stops(model.path.items);
  if (!items.length)
    return (
      <EmptyState icon={I.Check} title="No modules on this path">
        The diagnostic recognised every concept in this goal, so there is nothing left to study.
      </EmptyState>
    );
  const cert = model.path.certificates.find((c) => c.cluster_id === model.path.goal.cluster_id);
  return (
    <>
      <PlanNote goal={model.path.goal} />
      <Card as="ol" aria-label="Learning route" className="m-0 box-border w-full max-w-[760px] list-none self-center p-[clamp(18px,3vw,32px)]">
        {items.map((it, i) => {
          const v = stopView(it, model);
          const next = items[i + 1];
          const detourLine = it.kind === "branch" || next?.kind === "branch";
          const line = detourLine
            ? "border-dashed border-detour"
            : it.status === "passed"
              ? "border-solid border-mastery"
              : "border-solid border-track";
          const actionable = ACTIONABLE.includes(it.status);
          return (
            <Stop
              key={it.id}
              number={it.kind === "branch" ? `DETOUR · DEPTH ${it.depth}` : `STOP ${String(it.position + 1).padStart(2, "0")}`}
              title={it.title}
              view={v}
              depth={it.depth}
              line={line}
              highlight={it.id === highlightItemId}
              note={
                it.id === highlightItemId && (
                  <p className="m-0 mt-1 flex items-center gap-1.5 text-[13px] font-semibold text-mastery-deep">
                    <I.Branch className="size-3.5" />
                    You're back on this module. Retake its assessment to continue.
                  </p>
                )
              }
              actions={
                <>
                  {actionable && (
                    <Button size="sm" variant={it.kind === "branch" ? "detour" : "primary"} arrow onClick={() => onOpenItem(it.id)}>
                      {it.status === "in_progress" ? "Continue" : "Start"}
                    </Button>
                  )}
                  {onShowOnMap && (
                    <Button size="sm" variant="outline" onClick={() => onShowOnMap(it.concept_id)}>
                      On map
                    </Button>
                  )}
                </>
              }
            />
          );
        })}
        <Stop
          number="GOAL"
          title="Certificate"
          view={cert ? { kind: "mastered", sub: "Issued" } : { kind: "locked", sub: "Finish every stop" }}
          depth={0}
          last
        />
      </Card>
    </>
  );
}

/** L5: who ordered this path, the AI planner (with its reason) or the standard prerequisite order. */
function PlanNote({ goal }) {
  const note = planNote(goal);
  return (
    <Callout tone={note.ai ? "accent" : "info"} className="mb-4 box-border w-full max-w-[760px] self-center">
      <p className="m-0 flex flex-wrap items-center gap-2">
        <Chip tone={note.ai ? "accent" : "locked"} size="sm">
          {note.label}
        </Chip>
        <span>{note.text}</span>
      </p>
    </Callout>
  );
}
