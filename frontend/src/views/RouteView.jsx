// The path as a vertical route: main stops in order, refresher detours indented under the module they paused, and the
// certificate at the end. Built from GET /path items (with nested branches).
import { useEffect, useRef } from "react";
import { ACTIONABLE, conceptName } from "../lib/graph.js";
import { pct } from "../lib/format.js";
import { prefersReducedMotion } from "../lib/hooks.js";
import * as I from "../ui/icons.jsx";
import { Button, Card, EmptyState, IconDisc, STATUS, cx } from "../ui/kit.jsx";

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
      return { kind: "detour", sub: `Refresher · closes a gap in ${conceptName(item.concept_id)}`, ring: "border-[3px] border-dashed border-detour" };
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
      <ol aria-label="Learning route" className="relative">
        {items.map((it, i) => (
          <RouteItem key={it.id} item={it} lane="main" last={i === items.length - 1} onOpenItem={onOpenItem} highlightItemId={highlightItemId} />
        ))}
      </ol>
    </>
  );
}

/** Who ordered this path: the AI planner (with its reason) or the standard prerequisite order. */
function PlanNote({ goal }) {
  const ai = goal.plan_source && goal.plan_source !== "standard";
  return (
    <div className="mb-4 flex items-start gap-2 rounded-xl border border-ink-100 bg-ink-50/70 px-4 py-3 text-[13px] leading-relaxed text-ink-600">
      <I.Info className="mt-0.5 size-4 shrink-0 text-ink-500" />
      <p>
        <span className={cx("mr-2 rounded-full px-2 py-0.5 text-[11px] font-medium", ai ? "bg-signal-50 text-signal-700" : "bg-ink-100 text-ink-600")}>
          {ai ? "Personalised by AI" : "Standard path"}
        </span>
        {ai ? goal.plan_rationale : "Modules follow the prerequisite order, minus what the diagnostic recognised."}
      </p>
    </div>
  );
}
