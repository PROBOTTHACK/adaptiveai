// The path as a branch/merge route: main line, refresher lanes forking off the paused parent and merging back into it.
import { useEffect, useRef, useState } from "react";
import { ACTIONABLE, clusterName, conceptName } from "../lib/graph.js";
import { prefersReducedMotion } from "../lib/hooks.js";
import * as I from "../ui/icons.jsx";
import { Button, EmptyState, STATE, StatePill, cx } from "../ui/kit.jsx";

const ROW = {
  passed: "border-ink-100 bg-ink-50/70",
  available: "border-signal-200 bg-white shadow-[0_0_0_3px_rgb(110_91_245/0.08)]",
  in_progress: "border-signal-300 bg-white shadow-[0_0_0_3px_rgb(110_91_245/0.12)]",
  paused: "border-detour-300 bg-[repeating-linear-gradient(135deg,var(--color-detour-50)_0_8px,#fff_8px_16px)]",
  locked: "border-ink-100 bg-white",
};
const NODE = {
  passed: "bg-mastery-500 text-white",
  available: "bg-signal-600 text-white",
  in_progress: "bg-signal-600 text-white",
  paused: "bg-detour-400 text-ink-950",
  locked: "bg-ink-200 text-ink-500",
};

function RouteItem({ item, lane, last, onOpenItem, highlightItemId }) {
  const ref = useRef(null);
  const hl = item.id === highlightItemId;
  useEffect(() => {
    if (hl) ref.current?.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
  }, [hl]);
  const refresher = lane === "branch";
  const actionable = ACTIONABLE.includes(item.status);
  const activeBranch = item.branches.find((b) => b.status === "active");
  const Glyph = STATE[item.status].icon;
  return (
    <li className="relative pl-12">
      {!refresher && (
        <span aria-hidden="true" className={cx("absolute left-[19px] top-0 w-0.5 bg-ink-200", last && !item.branches.length ? "h-6" : "bottom-0")} />
      )}
      <span aria-hidden="true" className={cx("absolute left-[10px] top-[15px] z-10 grid size-5 place-items-center rounded-full ring-4 ring-white", NODE[item.status])}>
        <Glyph className="size-3" />
      </span>
      <div
        ref={ref}
        className={cx(
          "mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border px-4 py-3 transition-shadow duration-300",
          ROW[item.status],
          hl && "ring-2 ring-mastery-400 ring-offset-2"
        )}
      >
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-medium text-ink-500">
            {refresher ? `Refresher · depth ${item.depth}` : `Module ${item.position + 1}`} · {clusterName(item.concept_id)}
          </p>
          <p className={cx("truncate font-medium", item.status === "locked" ? "text-ink-500" : "text-ink-900")}>{item.title}</p>
          {item.status === "paused" && activeBranch && (
            <p className="mt-1 flex items-center gap-1.5 text-[12px] font-medium text-detour-700">
              <I.Pause className="size-3.5" />
              Paused. It resumes here when the refresher below is passed.
            </p>
          )}
          {hl && (
            <p className="mt-1 flex items-center gap-1.5 text-[12px] font-medium text-mastery-700">
              <I.Merge className="size-3.5" />
              You're back on this module. Retake its assessment to continue.
            </p>
          )}
        </div>
        <StatePill state={item.status} />
        {actionable && (
          <Button size="sm" variant={refresher ? "detour" : "primary"} iconRight={I.ArrowRight} onClick={() => onOpenItem(item.id)}>
            {item.status === "in_progress" ? "Continue" : "Start"}
          </Button>
        )}
      </div>
      {item.branches.map((b) => (
        <BranchLane key={b.id} branch={b} parent={item} onOpenItem={onOpenItem} highlightItemId={highlightItemId} />
      ))}
    </li>
  );
}

function BranchLane({ branch, parent, onOpenItem, highlightItemId }) {
  const resolved = branch.status === "resolved";
  const [open, setOpen] = useState(!resolved);
  const gaps = [...new Set(branch.items.map((i) => conceptName(i.concept_id)))];
  const dash = resolved ? undefined : "4 4";
  return (
    <div className="relative mb-3">
      {/* fork: from the parent's rail (x=20 in the parent row) into this lane's rail (x=20 here, 48px further right) */}
      <svg aria-hidden="true" className="absolute -left-[28px] -top-3 overflow-visible" width="48" height="28">
        <path d="M0,0 C0,18 48,10 48,28" fill="none" stroke="#f5a524" strokeWidth="2" strokeDasharray={dash} />
      </svg>
      <span
        aria-hidden="true"
        className={cx("absolute bottom-7 left-[19px] top-4 w-0 border-l-2", resolved ? "border-detour-300" : "border-dashed border-detour-400")}
      />
      <div className="relative pb-2 pl-12">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="inline-flex max-w-full flex-wrap items-center gap-x-2 gap-y-0.5 rounded-full bg-detour-50 px-3 py-1 text-left text-[12px] font-semibold text-detour-800 ring-1 ring-inset ring-detour-200 transition-colors hover:bg-detour-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-detour-500"
        >
          <I.Branch className="size-3.5" />
          Refresher · depth {branch.depth} · gap in {gaps.join(", ")}
          <span className="font-medium text-detour-700">{resolved ? "· merged" : "· active"}</span>
          <I.ChevronDown className={cx("size-3.5 transition-transform", open && "rotate-180")} />
        </button>
      </div>
      {open && (
        <ol aria-label={`Refresher for ${parent.title}`}>
          {branch.items.map((it, i) => (
            <RouteItem key={it.id} item={it} lane="branch" last={i === branch.items.length - 1} onOpenItem={onOpenItem} highlightItemId={highlightItemId} />
          ))}
        </ol>
      )}
      <div className="relative flex items-center gap-1.5 pb-3 pl-12 text-[12px] font-medium text-detour-700">
        <svg aria-hidden="true" className="absolute -bottom-1 -left-[28px] overflow-visible" width="48" height="24">
          <path d="M48,0 C48,16 0,8 0,24" fill="none" stroke="#f5a524" strokeWidth="2" strokeDasharray={dash} />
        </svg>
        <I.Merge className="size-3.5 shrink-0" />
        {resolved ? (
          <span>
            Merged back into <strong className="font-semibold">“{parent.title}”</strong>
          </span>
        ) : (
          <span>
            Merges back into <strong className="font-semibold">“{parent.title}”</strong> when passed
          </span>
        )}
      </div>
    </div>
  );
}

export function RouteView({ model, onOpenItem, highlightItemId }) {
  const items = model.path.items;
  if (!items.length)
    return (
      <EmptyState icon={I.Check} title="No modules on this path">
        The diagnostic recognised every concept in this goal, so there is nothing left to study.
      </EmptyState>
    );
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
