// App shell: a single `view` state instead of a router (SPEC section 8), plus the active goal that drives the top nav.
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, session } from "./api.js";
import { loadDraft, sessionStore } from "./lib/draft.js";
import { buildModel } from "./lib/graph.js";
import { AppContext, GuardContext, useLoad } from "./lib/hooks.js";
import { progress } from "./lib/stats.js";
import { nextView } from "./lib/view.js";
import { Loading, Skeleton } from "./ui/kit.jsx";
import { AppShell, Page } from "./ui/Shell.jsx";
import Assessment from "./views/Assessment.jsx";
import { Credentials, VerifyPage } from "./views/Credential.jsx";
import Dashboard from "./views/Dashboard.jsx";
import Diagnostic from "./views/Diagnostic.jsx";
import { Goals } from "./views/Goals.jsx";
import { Onboarding } from "./views/Onboarding.jsx";
import PathView from "./views/Path.jsx";
import Result from "./views/Result.jsx";
import NodeLesson from "./views/NodeLesson.jsx";
import Remedial from "./views/Remedial.jsx";
import NodeView from "./views/Node.jsx";
import Roadmap from "./views/Roadmap.jsx";
import Usage from "./views/Usage.jsx";
import Workspace from "./views/Workspace.jsx";

const verifyMatch = window.location.pathname.match(/^\/verify\/([^/]+)/);

/** After a page refresh, reopen an in-progress assessment from its draft (lib/draft.js); otherwise pick a landing view. */
function initialView() {
  const d = !verifyMatch && loadDraft(sessionStore(), session.get()?.user_id);
  return d ? { name: "assessment", goalId: d.goalId, itemId: d.itemId, attempt: d.attempt, meta: d.meta } : { name: "home" };
}

/** Which nav tab each view belongs to. */
const NAV_OF = {
  dashboard: "dashboard",
  path: "path",
  goals: "goals",
  diagnostic: "goals",
  roadmap: "dashboard",
  node: "lesson",
  nodeLesson: "lesson",
  remedial: "lesson",
  lesson: "lesson",
  assessment: "lesson",
  result: "path",
  credentials: "credentials",
  verify: "verify",
  usage: "usage",
};

export default function App() {
  const [user, setUser] = useState(session.get);
  const [view, setView] = useState(initialView);
  const [goals, setGoals] = useState(null);
  const [activeGoalId, setActiveGoalId] = useState(() => view.goalId ?? null);
  const [guard, setGuard] = useState(null);
  const [publicVerify, setPublicVerify] = useState(false);

  const go = useCallback((name, extra = {}) => {
    setView(nextView(name, extra));
    if (extra.goalId) setActiveGoalId(extra.goalId);
  }, []);
  const logout = useCallback(() => {
    api.signOut().catch(() => {}); // ends the server session; the screen changes either way
    session.clear();
    setUser(null);
    setGoals(null);
    setActiveGoalId(null);
    setGuard(null);
    setView({ name: "home" });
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

  // Landing: the most recent started goal's dashboard (a MERN track after its diagnostic, or a built roadmap), or the
  // goals page for a new learner.
  useEffect(() => {
    if (view.name !== "home" || goals === null) return;
    const latest = goals.find((g) => g.diagnostic_done || (g.kind === "roadmap" && g.curriculum_status === "ready"));
    if (latest) go("dashboard", { goalId: latest.id });
    else go("goals");
  }, [view.name, goals, go]);

  // The active goal's path feeds the nav: progress counter and "Lesson" (the module to resume).
  const active = useLoad(() => (user && activeGoalId ? api.path(activeGoalId) : Promise.resolve(null)), [user, activeGoalId, view.name, view.itemId]);
  const activeModel = useMemo(() => (active.data ? buildModel(active.data) : null), [active.data]);

  // Block body on purpose: newer browsers return a Promise from scrollTo, which must not become the effect's cleanup.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [view.name, view.itemId, view.goalId]);

  const resumeId = view.name === "assessment" ? view.itemId : activeModel?.resume?.id;
  // Same screens for both kinds of goal (M8c): a roadmap's items are topics (node ids) and refreshers ("rem<id>").
  const isRoadmap = (goalId) => goals?.find((g) => g.id === goalId)?.kind === "roadmap";
  const openGoalItem = (goalId, itemId) => {
    if (!isRoadmap(goalId)) return go("lesson", { goalId, itemId });
    const refresher = typeof itemId === "string" && itemId.startsWith("rem");
    if (refresher) go("remedial", { goalId, itemId: Number(itemId.slice(3)) });
    else go("node", { goalId, nodeId: itemId });
  };
  const navigate = (key) => {
    if (key === "dashboard" || key === "path") go(key, { goalId: activeGoalId });
    else if (key === "lesson") openGoalItem(activeGoalId, resumeId);
    else go(key);
  };
  const enabled = (key) => (key === "dashboard" || key === "path" ? !!activeGoalId : key === "lesson" ? !!(activeGoalId && resumeId) : true);

  let body;
  if (verifyMatch || (!user && publicVerify)) {
    body = (
      <VerifyPage
        standalone
        initialId={verifyMatch ? decodeURIComponent(verifyMatch[1]) : ""}
        onBack={verifyMatch ? undefined : () => setPublicVerify(false)}
      />
    );
  } else if (!user) {
    body = (
      <Onboarding
        onVerify={() => setPublicVerify(true)}
        onLogin={(u) => {
          session.set(u);
          setUser(u);
        }}
      />
    );
  } else {
    const dash = (goalId, highlightItemId) => go("dashboard", { goalId, highlightItemId });
    const openItem = (itemId) => openGoalItem(view.goalId, itemId);
    const toGoal = (goalId) => (goalId ? dash(goalId) : go("goals"));
    let content;
    switch (view.name) {
      case "dashboard":
        content = (
          <Dashboard
            key={view.goalId}
            goalId={view.goalId}
            highlightItemId={view.highlightItemId}
            onOpenItem={openItem}
            onCredentials={() => go("credentials")}
            onOpenPath={() => go("path", { goalId: view.goalId })}
            onClearHighlight={() => dash(view.goalId)}
            onOpenSchedule={() => go("roadmap", { roadmapId: view.goalId, goalId: view.goalId })}
          />
        );
        break;
      case "path":
        content = <PathView key={view.goalId} goalId={view.goalId} onOpenItem={openItem} onCredentials={() => go("credentials")} />;
        break;
      case "usage":
        content = <Usage goals={goals} />;
        break;
      case "credentials":
        content = <Credentials goals={goals} onOpenGoal={(goalId) => go("path", { goalId })} onVerify={(id) => go("verify", { publicId: id })} />;
        break;
      case "verify":
        content = (
          <VerifyPage key={view.publicId ?? ""} initialId={view.publicId ?? ""} onBack={() => (activeGoalId ? dash(activeGoalId) : go("goals"))} />
        );
        break;
      case "diagnostic":
        content = (
          <Diagnostic
            goal={view.goal}
            questions={view.questions}
            onDone={(goalId) => go("path", { goalId })}
            onDashboard={(goalId) => dash(goalId)}
          />
        );
        break;
      case "lesson":
        content = (
          <Workspace
            key={view.itemId}
            goalId={view.goalId}
            itemId={view.itemId}
            onExit={() => go("path", { goalId: view.goalId })}
            onStart={(attempt, meta) => go("assessment", { goalId: view.goalId, itemId: view.itemId, attempt, meta })}
          />
        );
        break;
      case "assessment":
        content = (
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
        content = (
          <Result
            goalId={view.goalId}
            itemId={view.itemId}
            result={view.result}
            attempt={view.attempt}
            meta={view.meta}
            onOpenItem={openItem}
            onDashboard={(hl) => dash(view.goalId, hl)}
            onPath={() => go("path", { goalId: view.goalId })}
            onCredentials={() => go("credentials")}
            onRetake={(attempt) => go("assessment", { goalId: view.goalId, itemId: view.itemId, attempt, meta: view.meta })}
          />
        );
        break;
      case "goals":
        content = (
          <Goals
            goals={goals}
            onOpen={(goalId) => dash(goalId)}
            onOpenRoadmap={(roadmapId) =>
              goals?.find((g) => g.id === roadmapId)?.curriculum_status === "ready" ? dash(roadmapId) : go("roadmap", { roadmapId })
            }
            onCreated={({ goal, diagnostic }) => go("diagnostic", { goal, questions: diagnostic })}
            onRoadmapCreated={({ goal }) => go("roadmap", { roadmapId: goal.id })}
          />
        );
        break;
      case "roadmap":
        // While a roadmap builds it has no path yet, so `roadmapId` (not goalId) until it is ready; built, it is the
        // weekly schedule reached from the dashboard (goalId set).
        content = (
          <Roadmap
            key={view.roadmapId}
            goalId={view.roadmapId}
            onBack={() => go("goals")}
            onReady={() => dash(view.roadmapId)}
            onDashboard={view.goalId ? () => dash(view.goalId) : undefined}
            onOpenNode={(nodeId) => go("node", { nodeId, goalId: view.roadmapId })}
            onOpenItem={(itemId) => go("remedial", { itemId, goalId: view.roadmapId })}
          />
        );
        break;
      case "node":
        content = (
          <NodeView
            key={view.nodeId}
            nodeId={view.nodeId}
            onBack={() => toGoal(view.goalId)}
            onOpenLesson={(lessonKey) => go("nodeLesson", { nodeId: view.nodeId, goalId: view.goalId, lessonKey })}
            onOpenItem={(itemId) => go("remedial", { itemId, goalId: view.goalId, fromNodeId: view.nodeId })}
            onCredentials={() => go("credentials")}
          />
        );
        break;
      case "remedial":
        content = (
          <Remedial
            key={view.itemId}
            itemId={view.itemId}
            goalId={view.goalId}
            onBack={() => (view.fromNodeId ? go("node", { nodeId: view.fromNodeId, goalId: view.goalId }) : toGoal(view.goalId))}
            onOpenNode={(nodeId) => go("node", { nodeId, goalId: view.goalId })}
          />
        );
        break;
      case "nodeLesson":
        content = (
          <NodeLesson
            key={view.lessonKey}
            nodeId={view.nodeId}
            lessonKey={view.lessonKey}
            onBack={() => go("node", { nodeId: view.nodeId, goalId: view.goalId })}
            onOpenLesson={(lessonKey) => go("nodeLesson", { nodeId: view.nodeId, goalId: view.goalId, lessonKey })}
          />
        );
        break;
      default:
        content = (
          <Loading label="Loading your goals">
            <Page>
              <Skeleton className="h-[420px] rounded-hero" />
            </Page>
          </Loading>
        );
    }
    body = (
      <AppShell
        active={NAV_OF[view.name]}
        enabled={enabled}
        onNavigate={navigate}
        progress={activeModel ? progress(activeModel) : null}
        guard={guard}
      >
        {content}
      </AppShell>
    );
  }
  return (
    <AppContext.Provider value={ctx}>
      <GuardContext.Provider value={setGuard}>{body}</GuardContext.Provider>
    </AppContext.Provider>
  );
}
