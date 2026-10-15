// Design-system primitives for "Ink & Signal". Tailwind only; tokens live in index.css @theme.
import { useContext, useId } from "react";
import { AppContext } from "../lib/hooks.js";
import * as I from "./icons.jsx";

export const cx = (...c) => c.filter(Boolean).join(" ");
export const focusRing = "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-500";
export const focusRingInk = "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-300";

const BTN_SIZE = {
  sm: "h-8 gap-1.5 rounded-lg px-3 text-[13px]",
  md: "h-10 gap-2 rounded-xl px-4 text-sm",
  lg: "h-12 gap-2 rounded-xl px-5 text-[15px]",
};
const BTN_VARIANT = {
  primary:
    "bg-signal-600 text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.18),0_8px_20px_-10px_rgb(90_69_224/0.8)] hover:bg-signal-700 disabled:bg-ink-200 disabled:text-ink-500 disabled:shadow-none",
  secondary:
    "border border-ink-200 bg-white text-ink-800 shadow-[0_1px_2px_rgb(17_22_41/0.05)] hover:border-ink-300 hover:bg-ink-50 disabled:bg-white disabled:text-ink-400",
  ghost: "text-ink-600 hover:bg-ink-100 hover:text-ink-900 disabled:bg-transparent disabled:text-ink-300",
  detour:
    "bg-detour-400 text-ink-950 shadow-[inset_0_1px_0_rgb(255_255_255/0.35),0_8px_20px_-10px_rgb(223_138_12/0.9)] hover:bg-detour-300 disabled:opacity-50",
  light: "bg-white text-ink-950 shadow-[0_8px_24px_-12px_rgb(0_0_0/0.6)] hover:bg-signal-50 disabled:opacity-60",
  glass: "border border-white/15 bg-white/10 text-white hover:bg-white/15 disabled:opacity-50",
};
const ON_INK = new Set(["light", "glass", "detour"]);

export function Button({
  as: Tag = "button",
  variant = "primary",
  size = "md",
  loading = false,
  icon: Icon,
  iconRight: IconRight,
  className,
  children,
  disabled,
  ...props
}) {
  const extra = Tag === "button" ? { type: "button", disabled: disabled || loading } : {};
  return (
    <Tag
      {...extra}
      aria-busy={loading || undefined}
      className={cx(
        "inline-flex shrink-0 select-none items-center justify-center whitespace-nowrap font-medium transition-[background-color,border-color,color,box-shadow,transform] duration-150 active:translate-y-px disabled:cursor-not-allowed disabled:active:translate-y-0",
        BTN_SIZE[size],
        BTN_VARIANT[variant],
        ON_INK.has(variant) ? focusRingInk : focusRing,
        className
      )}
      {...props}
    >
      {loading ? (
        <span aria-hidden="true" className="size-4 animate-spin rounded-full border-2 border-current border-r-transparent" />
      ) : (
        Icon && <Icon className="size-4" />
      )}
      {children}
      {IconRight && !loading && <IconRight className="size-4" />}
    </Tag>
  );
}

export function Panel({ as: Tag = "section", className, children, ...props }) {
  return (
    <Tag className={cx("rounded-2xl border border-ink-200/80 bg-white shadow-panel", className)} {...props}>
      {children}
    </Tag>
  );
}

export function Eyebrow({ className, children, ...props }) {
  return (
    <p className={cx("text-[11px] font-semibold uppercase tracking-[0.14em]", className ?? "text-ink-500")} {...props}>
      {children}
    </p>
  );
}

const PILL = {
  signal: "bg-signal-50 text-signal-700 ring-signal-200",
  mastery: "bg-mastery-50 text-mastery-700 ring-mastery-200",
  detour: "bg-detour-50 text-detour-700 ring-detour-200",
  ink: "bg-ink-50 text-ink-600 ring-ink-200",
  danger: "bg-danger-50 text-danger-700 ring-danger-100",
};
const PILL_DARK = {
  signal: "bg-signal-400/15 text-signal-200 ring-signal-400/30",
  mastery: "bg-mastery-400/15 text-mastery-200 ring-mastery-400/30",
  detour: "bg-detour-400/15 text-detour-200 ring-detour-400/30",
  ink: "bg-white/5 text-ink-300 ring-white/10",
  danger: "bg-danger-500/15 text-danger-100 ring-danger-500/30",
};

export function Pill({ tone = "ink", dark = false, icon: Icon, children, className }) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset",
        (dark ? PILL_DARK : PILL)[tone],
        className
      )}
    >
      {Icon && <Icon className="size-3" />}
      {children}
    </span>
  );
}

/** One vocabulary for concept/item states everywhere. */
export const STATE = {
  known: { label: "Known", tone: "mastery", icon: I.Check },
  mastered: { label: "Mastered", tone: "mastery", icon: I.Check },
  passed: { label: "Passed", tone: "mastery", icon: I.Check },
  in_progress: { label: "In progress", tone: "signal", icon: I.Play },
  available: { label: "Up next", tone: "signal", icon: I.Play },
  paused: { label: "Paused", tone: "detour", icon: I.Pause },
  locked: { label: "Locked", tone: "ink", icon: I.Lock },
};

export function StatePill({ state, dark }) {
  const m = STATE[state] ?? STATE.locked;
  return (
    <Pill tone={m.tone} dark={dark} icon={m.icon}>
      {m.label}
    </Pill>
  );
}

export const STATE_DOT = {
  known: "bg-mastery-300",
  mastered: "bg-mastery-500",
  passed: "bg-mastery-500",
  in_progress: "bg-signal-500",
  available: "bg-signal-500",
  paused: "bg-detour-400",
  locked: "bg-ink-300",
};

export function ProgressRing({ value, size = 64, stroke = 6, tone = "signal", track = "text-ink-100", label, children, className }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(100, value));
  const color = { signal: "text-signal-500", mastery: "text-mastery-500", detour: "text-detour-400", white: "text-white", danger: "text-danger-500" }[tone];
  return (
    <div
      className={cx("relative inline-grid shrink-0 place-items-center", className)}
      style={{ width: size, height: size }}
      role="img"
      aria-label={label ?? `${Math.round(v)}%`}
    >
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} stroke="currentColor" className={track} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          strokeWidth={stroke}
          stroke="currentColor"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - v / 100)}
          className={cx(color, "transition-[stroke-dashoffset] duration-700 ease-out")}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center">{children}</div>
    </div>
  );
}

const METER_FILL = { signal: "bg-signal-500", mastery: "bg-mastery-500", detour: "bg-detour-400", danger: "bg-danger-500", ink: "bg-ink-400" };

export function Meter({ value, tone = "signal", markers = [], label, className, height = "h-2", track = "bg-ink-100" }) {
  const v = Math.max(0, Math.min(1, value));
  return (
    <div
      className={cx("relative", markers.length && "mb-4", className)}
      role="meter"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(v * 100)}
      aria-label={label}
    >
      <div className={cx("overflow-hidden rounded-full", height, track)}>
        <div className={cx("h-full rounded-full transition-[width] duration-700 ease-out", METER_FILL[tone])} style={{ width: `${v * 100}%` }} />
      </div>
      {markers.map((m) => (
        <span key={m.at} aria-hidden="true" className="absolute -bottom-1 -top-1 w-px bg-ink-900/40" style={{ left: `${m.at * 100}%` }}>
          <span className="absolute top-full mt-0.5 -translate-x-1/2 text-[10px] tabular-nums text-ink-500">{m.label}</span>
        </span>
      ))}
    </div>
  );
}

export function Skeleton({ className, dark = false }) {
  return (
    <div
      aria-hidden="true"
      className={cx(
        "animate-shimmer rounded-lg bg-[length:200%_100%]",
        dark
          ? "bg-[linear-gradient(90deg,rgb(255_255_255/0.04),rgb(255_255_255/0.1),rgb(255_255_255/0.04))]"
          : "bg-[linear-gradient(90deg,var(--color-ink-100),var(--color-ink-50),var(--color-ink-100))]",
        className
      )}
    />
  );
}

export function Loading({ label = "Loading", className, children }) {
  return (
    <div role="status" aria-live="polite" className={className}>
      <span className="sr-only">{label}</span>
      {children}
    </div>
  );
}

export function EmptyState({ icon: Icon = I.Info, title, children, action, className }) {
  return (
    <div className={cx("flex flex-col items-center rounded-2xl border border-dashed border-ink-200 bg-white/60 px-6 py-10 text-center", className)}>
      <span className="grid size-12 place-items-center rounded-2xl bg-ink-100 text-ink-500">
        <Icon className="size-6" />
      </span>
      <h3 className="mt-4 font-display text-lg text-ink-900">{title}</h3>
      {children && <div className="mt-1 max-w-md text-sm leading-relaxed text-ink-500">{children}</div>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function errorMessage(error) {
  const s = error?.status;
  if (s === 401) return "Your session isn't recognised any more. Log in again to continue.";
  if (error?.name === "TimeoutError") return error.message;
  if (!s) return "Couldn't reach the AdaptiveAI server. Check that the API is running, then try again.";
  if (s >= 500) return `The server hit a problem (${s}). Try again in a moment.`;
  return error.message;
}

export function ErrorState({ error, onRetry, title = "Something went wrong", className }) {
  const { logout } = useContext(AppContext);
  return (
    <div role="alert" className={cx("flex flex-col items-start gap-4 rounded-2xl border border-danger-100 bg-danger-50/70 p-5 sm:flex-row sm:items-center", className)}>
      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-danger-100 text-danger-600">
        <I.Alert className="size-5" />
      </span>
      <div className="flex-1">
        <p className="font-semibold text-ink-900">{title}</p>
        <p className="mt-0.5 text-sm text-ink-600">{errorMessage(error)}</p>
      </div>
      {error?.status === 401 ? (
        <Button variant="secondary" onClick={logout}>
          Log in again
        </Button>
      ) : (
        onRetry && (
          <Button variant="secondary" icon={I.Refresh} onClick={onRetry}>
            Try again
          </Button>
        )
      )}
    </div>
  );
}

export function InlineError({ error }) {
  if (!error) return null;
  return (
    <p role="alert" className="flex items-start gap-2 rounded-xl border border-danger-100 bg-danger-50 px-3 py-2.5 text-sm text-danger-700">
      <I.Alert className="mt-0.5 size-4 shrink-0" />
      {typeof error === "string" ? error : errorMessage(error)}
    </p>
  );
}

export function Kbd({ children }) {
  return (
    <kbd className="rounded-md border border-ink-200 bg-white px-1.5 py-0.5 font-mono text-[11px] text-ink-600 shadow-[0_1px_0_var(--color-ink-200)]">
      {children}
    </kbd>
  );
}

/** Accessible tab switcher (roving tabindex, arrow keys). Panels use id `${base}-panel`. */
export function Segmented({ value, onChange, options, label, base, size = "md" }) {
  const auto = useId();
  const id = base ?? auto;
  function onKeyDown(e) {
    const i = options.findIndex((o) => o.value === value);
    const next = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : null;
    if (next === null) return;
    e.preventDefault();
    const o = options[(next + options.length) % options.length];
    onChange(o.value);
    document.getElementById(`${id}-tab-${o.value}`)?.focus();
  }
  return (
    <div role="tablist" aria-label={label} onKeyDown={onKeyDown} className={cx("inline-flex bg-ink-100", size === "sm" ? "rounded-lg p-0.5" : "rounded-xl p-1")}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            id={`${id}-tab-${o.value}`}
            type="button"
            role="tab"
            aria-selected={on}
            aria-controls={`${id}-panel`}
            tabIndex={on ? 0 : -1}
            onClick={() => onChange(o.value)}
            className={cx(
              "inline-flex items-center gap-1.5 font-medium transition-[background-color,color,box-shadow] duration-150",
              size === "sm" ? "rounded-md px-2.5 py-1 text-[12px]" : "rounded-lg px-3 py-1.5 text-[13px]",
              on ? "bg-white text-ink-900 shadow-[0_1px_2px_rgb(17_22_41/0.08),0_0_0_1px_rgb(17_22_41/0.04)]" : "text-ink-500 hover:text-ink-800",
              focusRing
            )}
          >
            {o.icon && <o.icon className={size === "sm" ? "size-3.5" : "size-4"} />}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
