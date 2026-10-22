// Data display: progress ring, meter, step segments, stat rows, stacked bar.
import { cx } from "./primitives.jsx";

const clamp01 = (v) => Math.max(0, Math.min(1, v));
const FILL = { accent: "bg-accent", mastery: "bg-mastery", detour: "bg-detour", ink: "bg-ink" };

/** Donut drawn with a conic gradient. `tone` and `track` are colour token names (e.g. "accent", "canvas-deep"). */
export function ConicRing({ value, size = 128, thickness = 14, tone = "accent", track = "canvas-deep", label, className, children }) {
  const deg = Math.round(clamp01(value) * 360);
  return (
    <div
      role="img"
      aria-label={label}
      className={cx("grid shrink-0 place-items-center rounded-full", className)}
      style={{ width: size, height: size, background: `conic-gradient(var(--color-${tone}) ${deg}deg, var(--color-${track}) 0deg)` }}
    >
      <div
        className="flex flex-col items-center justify-center rounded-full bg-white text-center"
        style={{ width: size - 2 * thickness, height: size - 2 * thickness }}
      >
        {children}
      </div>
    </div>
  );
}

const METER_H = { sm: "h-2.5", md: "h-3", lg: "h-3.5" };

/** Horizontal bar, optionally with threshold markers ({at, label}). */
export function Meter({ value, tone = "accent", size = "sm", track = "bg-canvas-deep", markers = [], label, className }) {
  const v = clamp01(value);
  return (
    <div
      role="meter"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(v * 100)}
      aria-label={label}
      className={cx("relative", markers.length > 0 && "mb-4", className)}
    >
      <div className={cx("overflow-hidden rounded-full", METER_H[size], track)}>
        <div className={cx("h-full rounded-full transition-[width] duration-700 ease-out", FILL[tone])} style={{ width: `${v * 100}%` }} />
      </div>
      {markers.map((m) => (
        <span key={m.at} aria-hidden="true" className="absolute -bottom-1 -top-1 w-px bg-ink/40" style={{ left: `${m.at * 100}%` }}>
          <span className="absolute top-full mt-0.5 -translate-x-1/2 text-[10px] tabular-nums text-ink-faint">{m.label}</span>
        </span>
      ))}
    </div>
  );
}

/** Step progress: the current step is a long pill. With `onJump` each step is a button. */
export function Segments({ total, current, isDone = () => false, isFlagged = () => false, onJump, label }) {
  const bar = (i) =>
    cx(
      "block h-2.5 rounded-full transition-[width,background-color] duration-200",
      i === current ? "w-7" : "w-2.5",
      i === current || isDone(i) ? "bg-ink" : "bg-track",
      isFlagged(i) && "outline-2 outline-offset-2 outline-detour"
    );
  return (
    <ol aria-label={label} className="m-0 flex list-none items-center gap-1.5 p-0">
      {Array.from({ length: total }, (_, i) => (
        <li key={i} className="flex">
          {onJump ? (
            <button
              type="button"
              onClick={() => onJump(i)}
              aria-current={i === current ? "step" : undefined}
              aria-label={`Question ${i + 1}: ${isDone(i) ? "answered" : "not answered"}${isFlagged(i) ? ", flagged" : ""}`}
              className="cursor-pointer rounded-full py-2"
            >
              <span className={bar(i)} />
            </button>
          ) : (
            <span aria-current={i === current ? "step" : undefined} className={bar(i)} />
          )}
        </li>
      ))}
    </ol>
  );
}

/** Label/value rows separated by hairlines. rows: [[label, value]]. */
export function StatRows({ rows, className }) {
  return (
    <dl className={cx("m-0 flex flex-col", className)}>
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-3 border-b border-canvas-deep py-2.5 last:border-0">
          <dt className="text-ink-faint">{k}</dt>
          <dd className="m-0 font-extrabold tabular-nums">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Proportional bar of parts ({n, className, label}); zero parts are skipped. */
export function StackBar({ parts, label, className }) {
  return (
    <div role="img" aria-label={label} className={cx("flex h-[22px] gap-[3px] overflow-hidden rounded-full", className)}>
      {parts
        .filter((p) => p.n > 0)
        .map((p) => (
          <div key={p.label} className={p.className} style={{ flex: p.n }} />
        ))}
    </div>
  );
}
