// Feedback: loading skeletons, error panels, empty states and inline callouts.
import { useContext } from "react";
import { AppContext } from "../lib/hooks.js";
import * as I from "./icons.jsx";
import { Button, Heading, IconDisc, cx } from "./primitives.jsx";

export function errorMessage(error) {
  const s = error?.status;
  if (s === 401) return "Your session isn't recognised any more. Log in again to continue.";
  if (error?.name === "TimeoutError") return error.message;
  if (!s) return "Couldn't reach the Adaptive AI server. Check that the API is running, then try again.";
  if (s >= 500) return `The server hit a problem (${s}). Try again in a moment.`;
  return error.message;
}

export function Skeleton({ className, dark = false }) {
  return (
    <div
      aria-hidden="true"
      className={cx(
        "animate-shimmer rounded-tile bg-[length:200%_100%]",
        dark
          ? "bg-[linear-gradient(90deg,rgb(255_255_255/0.05),rgb(255_255_255/0.12),rgb(255_255_255/0.05))]"
          : "bg-[linear-gradient(90deg,var(--color-canvas-deep),var(--color-paper),var(--color-canvas-deep))]",
        className
      )}
    />
  );
}

/** Live region wrapper for skeletons, so screen readers hear that something is loading. */
export function Loading({ label = "Loading", className, children }) {
  return (
    <div role="status" aria-live="polite" className={className}>
      <span className="sr-only">{label}</span>
      {children}
    </div>
  );
}

export function ErrorState({ error, onRetry, title = "Something went wrong", className }) {
  const { logout } = useContext(AppContext);
  return (
    <div role="alert" className={cx("flex flex-col items-start gap-4 rounded-card bg-peach p-5 sm:flex-row sm:items-center", className)}>
      <IconDisc icon={I.Alert} className="bg-ink text-white" />
      <div className="flex-1">
        <p className="m-0 font-extrabold">{title}</p>
        <p className="m-0 mt-0.5 text-sm text-ink-soft">{errorMessage(error)}</p>
      </div>
      {error?.status === 401 ? (
        <Button size="sm" variant="outline" onClick={logout}>
          Log in again
        </Button>
      ) : (
        onRetry && (
          <Button size="sm" variant="outline" icon={I.Refresh} onClick={onRetry}>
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
    <p role="alert" className="m-0 flex items-start gap-2 rounded-tile bg-peach px-4 py-3 text-sm font-medium text-detour-note">
      <I.Alert className="mt-0.5 size-4 shrink-0" />
      {typeof error === "string" ? error : errorMessage(error)}
    </p>
  );
}

export function EmptyState({ icon = I.Info, title, children, action, className }) {
  return (
    <div
      className={cx(
        "flex flex-col items-center rounded-panel border-[1.5px] border-dashed border-line bg-white/60 px-6 py-10 text-center",
        className
      )}
    >
      <IconDisc icon={icon} size="xl" className="bg-canvas-deep text-ink-faint" />
      <Heading as="h3" size="xs" className="mt-4">
        {title}
      </Heading>
      {children && <div className="mt-1 max-w-md text-sm text-ink-faint">{children}</div>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

const CALLOUT = {
  info: { box: "border-[1.5px] border-line bg-white text-ink-soft", icon: "text-accent" },
  accent: { box: "bg-sky text-ink-soft", icon: "text-accent" },
  mastery: { box: "bg-mint text-ink-soft", icon: "text-mastery-deep" },
  detour: { box: "border-[1.5px] border-dashed border-detour bg-detour-soft text-detour-note", icon: "text-detour-ink" },
};

/** Short note with an icon: hints, "why you're here", restored-draft notices. */
export function Callout({ tone = "info", icon: Icon = I.Info, title, children, action, className, ...props }) {
  const t = CALLOUT[tone];
  return (
    <div className={cx("flex items-start gap-3 rounded-[18px] px-4 py-3 text-sm", t.box, className)} {...props}>
      <Icon className={cx("mt-0.5 size-[18px] shrink-0", t.icon)} />
      <div className="min-w-0 flex-1">
        {title && <p className="m-0 font-extrabold text-ink">{title}</p>}
        {children}
      </div>
      {action}
    </div>
  );
}
