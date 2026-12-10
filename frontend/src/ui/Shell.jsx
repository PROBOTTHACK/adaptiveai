// App chrome: logo, top bar with the pill navigation, a leave-confirmation for guarded views, and page widths.
import { useContext, useState } from "react";
import { AppContext } from "../lib/hooks.js";
import * as I from "./icons.jsx";
import { Button, IconDisc, cx } from "./primitives.jsx";

export function Logo({ className }) {
  return (
    <span className={cx("flex items-center gap-2.5", className)}>
      <IconDisc icon={I.Logo} className="bg-ink text-white" />
      <span className="font-display text-[19px] font-bold">
        AdaptiveAI <span className="font-medium text-ink-faint">Lite</span>
      </span>
    </span>
  );
}

export const NAV = [
  { key: "dashboard", label: "Dashboard", icon: I.Dashboard },
  { key: "path", label: "Path", icon: I.Logo },
  { key: "goals", label: "Goals", icon: I.Clipboard },
  { key: "lesson", label: "Lesson", icon: I.Book },
  { key: "credentials", label: "Certificate", icon: I.Award },
  { key: "verify", label: "Verify", icon: I.Shield },
  { key: "usage", label: "AI usage", icon: I.Database },
];

function NavBar({ active, enabled, onGo }) {
  return (
    <nav aria-label="Main" className="order-3 flex flex-[1_1_100%] justify-center">
      <ul className="m-0 flex max-w-full list-none gap-1 overflow-x-auto rounded-[32px] bg-ink p-1.5">
        {NAV.map((n) => {
          const on = n.key === active;
          return (
            <li key={n.key}>
              <button
                type="button"
                aria-current={on ? "page" : undefined}
                disabled={!enabled(n.key)}
                onClick={() => onGo(n.key)}
                className={cx(
                  "flex h-11 cursor-pointer items-center gap-2 whitespace-nowrap rounded-full px-4 text-[15px] font-semibold transition-colors",
                  on ? "bg-white text-ink" : "text-ink-nav hover:bg-white/10",
                  "disabled:cursor-not-allowed disabled:opacity-35 disabled:hover:bg-transparent"
                )}
              >
                <n.icon />
                {n.label}
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function Learner({ progress }) {
  const { user, logout } = useContext(AppContext);
  return (
    <div className="flex h-11 items-center gap-2 rounded-full bg-canvas-deep pl-4 pr-1.5 font-bold">
      {progress && (
        <span className="font-display tabular-nums" title="Concepts done in this goal">
          {progress.done}/{progress.total}
        </span>
      )}
      <button
        type="button"
        onClick={logout}
        aria-label={`Signed in as ${user?.name}. Switch learner`}
        title="Switch learner"
        className="grid size-[34px] cursor-pointer place-items-center rounded-full border-2 border-ink bg-butter font-display font-extrabold uppercase"
      >
        {user?.name?.[0]}
      </button>
    </div>
  );
}

/**
 * Logged-in frame. `enabled(key)` says which nav items can open; `guard` ({message, onLeave}, see useNavGuard) asks
 * before leaving the current view.
 */
export function AppShell({ active, enabled = () => true, onNavigate, progress, guard, children }) {
  const [pending, setPending] = useState(null);
  const go = (key) => (guard ? setPending(key) : onNavigate(key));
  const leave = () => {
    guard?.onLeave();
    setPending(null);
    onNavigate(pending);
  };
  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#main"
        className="sr-only z-50 rounded-full bg-white px-4 py-2 font-bold shadow-lift focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        Skip to content
      </a>
      <header className="flex flex-wrap items-center justify-between gap-3 px-[clamp(16px,3vw,32px)] py-4">
        <Logo />
        <NavBar active={active} enabled={enabled} onGo={go} />
        <Learner progress={progress} />
      </header>
      {pending && guard && (
        <div role="alert" className="mx-[clamp(16px,3vw,32px)] mb-3 flex flex-wrap items-center gap-3 rounded-tile bg-butter px-5 py-3">
          <span className="font-semibold">{guard.message}</span>
          <span className="ml-auto flex gap-2">
            <Button size="sm" variant="primary" onClick={leave}>
              Leave
            </Button>
            <Button size="sm" variant="outline" autoFocus onClick={() => setPending(null)}>
              Stay
            </Button>
          </span>
        </div>
      )}
      <main id="main" className="box-border flex-1 px-[clamp(16px,3vw,32px)] pb-12 pt-2">
        {children}
      </main>
    </div>
  );
}

const WIDTH = { wide: "max-w-[1360px]", lesson: "max-w-[1120px]", medium: "max-w-[900px]", narrow: "max-w-[760px]", slim: "max-w-[640px]" };

/** Centred page column with the standard entrance animation and vertical rhythm. */
export function Page({ width = "wide", gap = "gap-5", className, children }) {
  return <div className={cx("mx-auto flex animate-rise flex-col", WIDTH[width], gap, className)}>{children}</div>;
}
