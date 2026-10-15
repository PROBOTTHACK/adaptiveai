// App chrome: ink sidebar shell for browsing views, slim focus shell for the learning workspace.
import { useContext, useEffect, useState } from "react";
import { fmtDate } from "../lib/format.js";
import { AppContext } from "../lib/hooks.js";
import * as I from "./icons.jsx";
import { Button, Eyebrow, cx, focusRingInk } from "./kit.jsx";

export function Logo({ onInk = true, className }) {
  return (
    <span className={cx("flex items-center gap-2.5", className)}>
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden="true">
        <rect width="32" height="32" rx="9" fill={onInk ? "#1d2440" : "#0b0f1c"} />
        <path d="M9 22L16 10" stroke="#8c7cfb" strokeWidth="2" strokeLinecap="round" />
        <path d="M16 10c5 2 7.5 6 7 12" fill="none" stroke="#f5a524" strokeWidth="2" strokeDasharray="2.6 2.6" strokeLinecap="round" />
        <path d="M9 22h14" stroke="#33c2a3" strokeWidth="2" strokeLinecap="round" />
        <circle cx="9" cy="22" r="2.7" fill="#33c2a3" />
        <circle cx="16" cy="10" r="2.7" fill="#ada1ff" />
        <circle cx="23" cy="22" r="2.7" fill="#f5a524" />
      </svg>
      <span className={cx("font-display text-[19px] font-semibold tracking-tight", onInk ? "text-white" : "text-ink-950")}>
        AdaptiveAI
        <span className={cx("ml-1.5 align-middle font-mono text-[9px] font-semibold uppercase tracking-[0.2em]", onInk ? "text-signal-300" : "text-signal-600")}>
          Lite
        </span>
      </span>
    </span>
  );
}

const NAV = [
  { key: "dashboard", label: "Dashboard", icon: I.Home },
  { key: "goals", label: "Goals", icon: I.Target },
  { key: "credentials", label: "Credentials", icon: I.Award },
];

function Sidebar({ nav, goals, activeGoalId, go }) {
  const { user, logout } = useContext(AppContext);
  const started = goals.filter((g) => g.diagnostic_done);
  return (
    <>
      <div className="px-5 pb-6 pt-6">
        <Logo />
      </div>
      <nav aria-label="Primary" className="px-3">
        <ul className="space-y-1">
          {NAV.map((it) => {
            const disabled = it.key === "dashboard" && !activeGoalId;
            const on = nav === it.key;
            return (
              <li key={it.key}>
                <button
                  type="button"
                  disabled={disabled}
                  aria-current={on ? "page" : undefined}
                  onClick={() => go({ name: it.key, goalId: activeGoalId })}
                  className={cx(
                    "flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors duration-150",
                    on ? "bg-white/10 text-white shadow-[inset_0_0_0_1px_rgb(255_255_255/0.08)]" : "text-ink-300 hover:bg-white/5 hover:text-white",
                    "disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent",
                    focusRingInk
                  )}
                >
                  <it.icon className={cx("size-[18px]", on ? "text-signal-300" : "")} />
                  {it.label}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="mt-8 px-5">
        <Eyebrow className="text-ink-400">Your goals</Eyebrow>
      </div>
      <ul className="mt-2 min-h-0 flex-1 space-y-0.5 overflow-y-auto px-3 pb-4">
        {started.length === 0 ? (
          <li className="px-3 py-2 text-[13px] text-ink-400">No goals yet.</li>
        ) : (
          started.map((g) => {
            const on = g.id === activeGoalId && nav === "dashboard";
            return (
              <li key={g.id}>
                <button
                  type="button"
                  aria-current={on ? "page" : undefined}
                  onClick={() => go({ name: "dashboard", goalId: g.id })}
                  className={cx(
                    "flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] transition-colors duration-150",
                    on ? "bg-white/[0.07] text-white" : "text-ink-300 hover:bg-white/5 hover:text-white",
                    focusRingInk
                  )}
                >
                  <span
                    aria-hidden="true"
                    className={cx("size-2 shrink-0 rounded-full", g.status === "completed" ? "bg-mastery-400" : on ? "bg-signal-300" : "bg-ink-600")}
                  />
                  <span className="min-w-0 flex-1 truncate">{g.cluster_name}</span>
                  <span className="shrink-0 text-[11px] tabular-nums text-ink-400">
                    {g.status === "completed" ? "done" : fmtDate(g.deadline, "short")}
                  </span>
                </button>
              </li>
            );
          })
        )}
      </ul>
      <div className="flex items-center gap-3 border-t border-white/10 p-4">
        <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-full bg-signal-500/20 font-semibold text-signal-200">
          {user?.name?.[0]?.toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-white">{user?.name}</p>
          <p className="text-[11px] text-ink-400">Name-only sign-in</p>
        </div>
        <button
          type="button"
          onClick={logout}
          aria-label="Log out"
          title="Log out"
          className={cx("grid size-9 place-items-center rounded-lg text-ink-300 transition-colors hover:bg-white/10 hover:text-white", focusRingInk)}
        >
          <I.LogOut className="size-[18px]" />
        </button>
      </div>
    </>
  );
}

export function AppShell({ nav, goals, activeGoalId, onNavigate, children }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  const go = (to) => {
    setOpen(false);
    onNavigate(to);
  };
  const sidebar = <Sidebar nav={nav} goals={goals} activeGoalId={activeGoalId} go={go} />;
  return (
    <div className="min-h-screen bg-paper text-ink-800 lg:grid lg:grid-cols-[272px_minmax(0,1fr)]">
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-white px-3 py-2 text-sm font-medium text-ink-900 shadow-lift focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        Skip to content
      </a>
      <aside className="sticky top-0 hidden h-screen flex-col bg-ink-950 text-ink-200 lg:flex">{sidebar}</aside>
      <header className="sticky top-0 z-30 flex items-center justify-between bg-ink-950 px-4 py-3 lg:hidden">
        <Logo />
        <button
          type="button"
          aria-label="Open navigation"
          aria-expanded={open}
          onClick={() => setOpen(true)}
          className={cx("grid size-10 place-items-center rounded-lg text-white hover:bg-white/10", focusRingInk)}
        >
          <I.Menu className="size-5" />
        </button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-ink-950/60 backdrop-blur-sm" onClick={() => setOpen(false)} />
          <aside role="dialog" aria-modal="true" aria-label="Navigation" className="absolute inset-y-0 left-0 flex w-[min(300px,86vw)] animate-rise flex-col bg-ink-950 text-ink-200">
            <button
              type="button"
              autoFocus
              aria-label="Close navigation"
              onClick={() => setOpen(false)}
              className={cx("absolute right-3 top-5 grid size-9 place-items-center rounded-lg text-ink-300 hover:bg-white/10 hover:text-white", focusRingInk)}
            >
              <I.X className="size-5" />
            </button>
            {sidebar}
          </aside>
        </div>
      )}
      <main id="main" className="min-w-0 px-4 py-6 sm:px-6 lg:px-10 lg:py-10">
        <div className="mx-auto max-w-[1240px]">{children}</div>
      </main>
    </div>
  );
}

/** Distraction-free frame for lesson, diagnostic, assessment and results. */
export function FocusShell({ crumbs = [], onExit, exitLabel = "Dashboard", exitConfirm, right, children }) {
  const [confirming, setConfirming] = useState(false);
  return (
    <div className="min-h-screen bg-paper text-ink-800">
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-white px-3 py-2 text-sm font-medium text-ink-900 shadow-lift focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-30 border-b border-ink-200/70 bg-paper/85 backdrop-blur-md">
        <div className="mx-auto flex min-h-14 max-w-[1320px] flex-wrap items-center gap-3 px-4 py-2 sm:px-6">
          {confirming ? (
            <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-ink-700">{exitConfirm}</span>
              <Button size="sm" variant="secondary" onClick={onExit}>
                Leave
              </Button>
              <Button size="sm" variant="ghost" autoFocus onClick={() => setConfirming(false)}>
                Stay
              </Button>
            </div>
          ) : (
            <>
              <Button size="sm" variant="ghost" icon={I.ArrowLeft} onClick={() => (exitConfirm ? setConfirming(true) : onExit())}>
                {exitLabel}
              </Button>
              <span aria-hidden="true" className="hidden h-5 w-px bg-ink-200 sm:block" />
              <nav aria-label="Breadcrumb" className="hidden min-w-0 sm:block">
                <ol className="flex items-center gap-1.5 text-[13px] text-ink-500">
                  {crumbs.map((c, i) => (
                    <li key={i} className="flex min-w-0 items-center gap-1.5">
                      {i > 0 && <I.ChevronRight className="size-3.5 shrink-0 text-ink-300" />}
                      <span
                        className={cx("truncate", i === crumbs.length - 1 && "font-medium text-ink-800")}
                        aria-current={i === crumbs.length - 1 ? "page" : undefined}
                      >
                        {c}
                      </span>
                    </li>
                  ))}
                </ol>
              </nav>
            </>
          )}
          <div className="ml-auto flex items-center gap-3">{right}</div>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-[1320px] px-4 py-6 sm:px-6 lg:py-10">
        {children}
      </main>
    </div>
  );
}
