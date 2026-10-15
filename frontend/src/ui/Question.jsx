// Shared question UI for the diagnostic and the assessment: option cards, step rail, keyboard shortcuts.
import { useEffect } from "react";
import { cx, focusRing } from "./kit.jsx";
import * as I from "./icons.jsx";

const LETTERS = "ABCDEFGH";

export function OptionList({ q, value, onChange, disabled = false }) {
  return (
    <div role="radiogroup" aria-labelledby={`${q.id}-prompt`} className="space-y-3">
      {q.options.map((opt, i) => {
        const on = value === i;
        return (
          <label
            key={i}
            className={cx(
              "group relative flex cursor-pointer items-start gap-4 rounded-2xl border bg-white px-4 py-4 transition-[border-color,box-shadow,background-color] duration-150 sm:px-5",
              on ? "border-signal-500 bg-signal-50/70 shadow-[0_0_0_3px_rgb(110_91_245/0.15)]" : "border-ink-200 hover:border-ink-300 hover:bg-ink-50/70",
              "has-[input:focus-visible]:outline-2 has-[input:focus-visible]:outline-offset-2 has-[input:focus-visible]:outline-signal-500",
              disabled && "cursor-not-allowed opacity-60"
            )}
          >
            <input type="radio" className="sr-only" name={q.id} checked={on} disabled={disabled} onChange={() => onChange(i)} />
            <span
              aria-hidden="true"
              className={cx(
                "grid size-8 shrink-0 place-items-center rounded-lg border font-mono text-[13px] font-medium transition-colors duration-150",
                on ? "border-signal-600 bg-signal-600 text-white" : "border-ink-200 bg-ink-50 text-ink-600 group-hover:border-ink-300"
              )}
            >
              {on ? <I.Check className="size-4" /> : LETTERS[i]}
            </span>
            <span className="pt-1 text-[15px] leading-relaxed text-ink-800">{opt}</span>
          </label>
        );
      })}
    </div>
  );
}

/** Segmented step rail; each segment jumps to its question. */
export function QuestionStepper({ total, current, answered, flagged = () => false, onJump, label = "Questions" }) {
  return (
    <ol aria-label={label} className="flex gap-1.5">
      {Array.from({ length: total }, (_, i) => (
        <li key={i} className="flex-1">
          <button
            type="button"
            onClick={() => onJump(i)}
            aria-current={i === current ? "step" : undefined}
            aria-label={`Question ${i + 1}: ${answered(i) ? "answered" : "not answered"}${flagged(i) ? ", flagged" : ""}`}
            className={cx("group block w-full rounded py-2", focusRing)}
          >
            <span
              className={cx(
                "block h-1.5 rounded-full transition-colors duration-200",
                i === current ? "bg-signal-600" : answered(i) ? "bg-signal-300" : "bg-ink-200 group-hover:bg-ink-300",
                flagged(i) && "outline-2 outline-offset-1 outline-detour-400"
              )}
            />
          </button>
        </li>
      ))}
    </ol>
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
