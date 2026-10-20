// Shared question UI for the diagnostic and the assessment: pastel question card, answer cards, keyboard shortcuts.
import { useEffect } from "react";
import { pastelAt } from "./concepts.js";
import { Chip, cx } from "./primitives.jsx";

const LETTERS = "ABCDEFGH";

/** Pastel card with the concept chip, the n/total counter, the prompt and (as children) the answers. */
export function QuestionCard({ q, index, total, chip, tone = pastelAt(index), headingRef, children }) {
  return (
    <div className={cx("flex animate-rise flex-col gap-5 rounded-hero p-[clamp(22px,4vw,40px)]", tone)}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        {chip}
        <span className="font-display text-lg font-extrabold tabular-nums">
          {index + 1}
          <span className="text-ink-muted">/{total}</span>
        </span>
      </div>
      <h1
        id={`${q.id}-prompt`}
        ref={headingRef}
        tabIndex={-1}
        className="m-0 text-pretty font-display text-[clamp(24px,3vw,32px)] font-bold leading-[1.2] tracking-[-0.02em] outline-none"
      >
        {q.question}
      </h1>
      {children}
    </div>
  );
}

/** Concept label for a QuestionCard. */
export const QuestionChip = ({ children, mono }) => (
  <Chip tone="glass" size="lg" mono={mono}>
    {children}
  </Chip>
);

/** Radio answers as large cards; the chosen one turns ink. `columns` lays them out in a responsive grid. */
export function OptionList({ q, value, onChange, columns = false, disabled = false }) {
  return (
    <div
      role="radiogroup"
      aria-labelledby={`${q.id}-prompt`}
      className={cx("grid gap-2.5", columns && "grid-cols-[repeat(auto-fit,minmax(min(280px,100%),1fr))]")}
    >
      {q.options.map((opt, i) => {
        const on = value === i;
        return (
          <label
            key={i}
            className={cx(
              "lift flex min-h-16 cursor-pointer items-center gap-3 rounded-tile border-2 border-ink px-4 py-3 text-base font-semibold",
              on ? "bg-ink text-white" : "bg-white text-ink",
              "has-[input:focus-visible]:outline-3 has-[input:focus-visible]:outline-offset-2 has-[input:focus-visible]:outline-accent",
              disabled && "cursor-not-allowed opacity-60"
            )}
          >
            <input type="radio" className="sr-only" name={q.id} checked={on} disabled={disabled} onChange={() => onChange(i)} />
            <span
              aria-hidden="true"
              className={cx(
                "grid size-8 shrink-0 place-items-center rounded-full font-display font-extrabold",
                on ? "bg-white text-ink" : "bg-ink text-white"
              )}
            >
              {LETTERS[i]}
            </span>
            <span>{opt}</span>
          </label>
        );
      })}
    </div>
  );
}

/** 1-9 / A-H pick an option; Left/Right move between questions (not while a radio has focus, which owns the arrows). */
export function useQuestionKeys({ count, onPick, onPrev, onNext, enabled = true }) {
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const t = e.target;
      const tag = t?.tagName;
      if (tag === "TEXTAREA" || tag === "SELECT" || (tag === "INPUT" && t.type !== "radio")) return;
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        if (t?.type === "radio") return;
        e.preventDefault();
        (e.key === "ArrowRight" ? onNext : onPrev)?.();
        return;
      }
      const k = e.key.toLowerCase();
      const n = /^[1-9]$/.test(k) ? Number(k) - 1 : "abcdefgh".indexOf(k);
      if (n >= 0 && n < count) {
        e.preventDefault();
        onPick(n);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [count, onPick, onPrev, onNext, enabled]);
}
