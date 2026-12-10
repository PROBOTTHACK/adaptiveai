// "Why?" drawer (M9a): a link that opens a side panel explaining a topic's (or the roadmap's) decisions:
// what happened, the fixed rule, the reason, and whether the AI or a rule decided. Read-only.
import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useLoad } from "../lib/hooks.js";
import { entryTone, inputLines, shortDate, sourceBadge } from "../lib/why.js";
import { ErrorState, Skeleton } from "./feedback.jsx";
import * as I from "./icons.jsx";
import { Button, Chip, Dot, Heading, Kicker, cx } from "./primitives.jsx";

function Timeline({ goalId, nodeId }) {
  const { data, error, loading, reload } = useLoad(() => api.decisions(goalId, nodeId), [goalId, nodeId]);
  if (loading && !data) return <Skeleton className="h-40 rounded-card" />;
  if (error) return <ErrorState error={error} onRetry={reload} title="Couldn't load the reasons" />;
  if (!data.length)
    return <p className="m-0 text-ink-muted">Nothing has been decided here yet. Tests, refreshers and re-plans will show up here.</p>;
  return (
    <ol className="m-0 flex list-none flex-col gap-4 p-0">
      {data.map((e) => {
        const badge = sourceBadge(e);
        return (
          <li key={e.id} className="flex gap-3">
            <Dot size="md" className={cx("mt-1.5", entryTone(e))} />
            <div className="flex min-w-0 flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold">{e.title}</span>
                <Chip size="sm" tone={badge.tone}>
                  {badge.label}
                </Chip>
              </div>
              {e.rationale && <p className="m-0 text-ink-soft">{e.rationale}</p>}
              {e.rule && <p className="m-0 text-sm text-ink-muted">Rule: {e.rule}</p>}
              {inputLines(e.inputs).map((line) => (
                <p key={line} className="m-0 text-sm text-ink-muted">
                  {line}
                </p>
              ))}
              <span className="text-xs text-ink-faint">{shortDate(e.at)}</span>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** The side panel itself (also opened by the intent box). `nodeId` optional: without it, the whole roadmap. */
export function WhyDrawer({ goalId, nodeId, title = "Why is this here?", onClose }) {
  useEffect(() => {
    const onKey = (ev) => ev.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-ink/30" onClick={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="flex h-full w-full max-w-[440px] animate-rise flex-col gap-5 overflow-y-auto bg-white p-6 shadow-lift"
        onClick={(ev) => ev.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <Kicker>Why?</Kicker>
            <Heading size="xs">{title}</Heading>
          </div>
          <Button autoFocus size="sm" variant="muted" round icon={I.X} aria-label="Close" onClick={onClose} />
        </div>
        <Timeline goalId={goalId} nodeId={nodeId} />
      </aside>
    </div>
  );
}

/** `nodeId` optional: without it, the whole roadmap's decisions. `label` is the link text. */
export function WhyLink({ goalId, nodeId, title = "Why is this here?", label = "Why?", className }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef(null); // Button does not forward refs: focus goes back to the link through its wrapper
  if (!goalId) return null;
  const close = () => {
    setOpen(false);
    requestAnimationFrame(() => wrap.current?.querySelector("button")?.focus());
  };
  return (
    <span ref={wrap} className="contents">
      <Button size="sm" variant="ghost" icon={I.Info} className={className} onClick={() => setOpen(true)} aria-haspopup="dialog">
        {label}
      </Button>
      {open && <WhyDrawer goalId={goalId} nodeId={nodeId} title={title} onClose={close} />}
    </span>
  );
}
