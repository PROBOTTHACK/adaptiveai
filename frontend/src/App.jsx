// App shell: a single `view` state instead of a router (SPEC section 8).
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, session } from "./api.js";
import { loadDraft, sessionStore } from "./lib/draft.js";
import { AppContext } from "./lib/hooks.js";
import { nextView } from "./lib/view.js";
import { AppShell } from "./ui/Shell.jsx";
import Assessment from "./views/Assessment.jsx";
import { Credentials, Verify } from "./views/Credential.jsx";
import Dashboard from "./views/Dashboard.jsx";
import Diagnostic from "./views/Diagnostic.jsx";
import Result from "./views/Result.jsx";
import { Goals, Login } from "./views/Start.jsx";
import Workspace from "./views/Workspace.jsx";

const verifyMatch = window.location.pathname.match(/^\/verify\/([^/]+)/);

/** After a page refresh, reopen an in-progress assessment from its draft (lib/draft.js); otherwise the goal list. */
function initialView() {
  const d = !verifyMatch && loadDraft(sessionStore(), session.get()?.user_id);
  return d ? { name: "assessment", goalId: d.goalId, itemId: d.itemId, attempt: d.attempt, meta: d.meta } : { name: "goals" };
}

export default function App() {
  const [user, setUser] = useState(session.get);
  const [view, setView] = useState(initialView);
  const [goals, setGoals] = useState(null);
  const [activeGoalId, setActiveGoalId] = useState(() => view.goalId ?? null);

  const go = useCallback((name, extra = {}) => {
    setView(nextView(name, extra));
    if (extra.goalId) setActiveGoalId(extra.goalId);
  }, []);
  const logout = useCallback(() => {
    session.clear();
    setUser(null);
    setGoals(null);
    setActiveGoalId(null);
    setView({ name: "goals" });
  }, []);
  const ctx = useMemo(() => ({ user, logout }), [user, logout]);

  useEffect(() => {
    if (!user) return;
    let live = true;
    api
      .goals()
      .then((g) => live && setGoals(g))
      .catch((e) => {
        if (e.status === 401) logout();
        else if (live) setGoals((prev) => prev ?? []);
      });
    return () => {
      live = false;
    };
  }, [user, view.name, logout]);
  // Block body on purpose: newer browsers return a Promise from scrollTo, which must not become the effect's cleanup.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [view.name, view.itemId, view.goalId]);

  let body;
  if (verifyMatch) {
    body = <Verify publicId={decodeURIComponent(verifyMatch[1])} />;
  } else if (!user) {
    body = (
      <Login
        onLogin={(u) => {
          session.set(u);
          setUser(u);
        }}
      />
    );
  } else {
    const dash = (goalId, highlightItemId) => go("dashboard", { goalId, highlightItemId });
    const openItem = (itemId) => go("lesson", { goalId: view.goalId, itemId });
    const shell = (nav, content) => (
      <AppShell nav={nav} goals={goals ?? []} activeGoalId={activeGoalId} onNavigate={(v) => go(v.name, v.goalId ? { goalId: v.goalId } : {})}>
        {content}
      </AppShell>
    );
    switch (view.name) {
      case "dashboard":
        body = shell(
          "dashboard",
          <Dashboard
            key={view.goalId}
            goalId={view.goalId}
            highlightItemId={view.highlightItemId}
            onOpenItem={openItem}
            onCredentials={() => go("credentials")}
            onClearHighlight={() => dash(view.goalId)}
          />
        );
        break;
      case "credentials":
        body = shell("credentials", <Credentials goals={goals} onOpenGoal={(goalId) => dash(goalId)} />);
        break;
      case "diagnostic":
        body = <Diagnostic goal={view.goal} questions={view.questions} onDone={(goalId) => dash(goalId)} onExit={() => go("goals")} />;
        break;
      case "lesson":
        body = (
          <Workspace
            key={view.itemId}
            goalId={view.goalId}
            itemId={view.itemId}
            onExit={() => dash(view.goalId)}
            onStart={(attempt, meta) => go("assessment", { goalId: view.goalId, itemId: view.itemId, attempt, meta })}
          />
        );
        break;
      case "assessment":
        body = (
          <Assessment
            key={view.attempt.attempt_id}
            userId={user.user_id}
            goalId={view.goalId}
            itemId={view.itemId}
            attempt={view.attempt}
            meta={view.meta}
            onResult={(result) => go("result", { ...view, result })}
            onExit={() => go("lesson", { goalId: view.goalId, itemId: view.itemId })}
            onDashboard={() => dash(view.goalId)}
          />
        );
        break;
      case "result":
        body = (
          <Result
            goalId={view.goalId}
            itemId={view.itemId}
            result={view.result}
            attempt={view.attempt}
            meta={view.meta}
            onOpenItem={openItem}
            onDashboard={(hl) => dash(view.goalId, hl)}
            onCredentials={() => go("credentials")}
            onRetake={(attempt) => go("assessment", { goalId: view.goalId, itemId: view.itemId, attempt, meta: view.meta })}
          />
        );
        break;
      default:
        body = shell(
          "goals",
          <Goals goals={goals} onOpen={(goalId) => dash(goalId)} onCreated={({ goal, diagnostic }) => go("diagnostic", { goal, questions: diagnostic })} />
        );
    }
  }
  return <AppContext.Provider value={ctx}>{body}</AppContext.Provider>;
}
