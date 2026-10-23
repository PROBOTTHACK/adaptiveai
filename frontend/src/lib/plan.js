// L5 personalisation on the client: the optional learner profile sent with a new goal, and the note explaining who
// ordered the path. Pure, so node tests cover it.

export const LEVELS = ["beginner", "intermediate", "advanced"];
export const PROFILE_MAX = 300; // SPEC 7a: each profile field <= 300 chars

/** Profile body for POST /goals: a known level, trimmed and capped free text. */
export function goalProfile({ level, background = "", aims = "" } = {}) {
  const clip = (s) => String(s).trim().slice(0, PROFILE_MAX);
  return { level: LEVELS.includes(level) ? level : "beginner", background: clip(background), aims: clip(aims) };
}

/** Who ordered this path: the AI planner (with its reason) or the standard prerequisite order. */
export function planNote(goal) {
  const ai = Boolean(goal?.plan_source && goal.plan_source !== "standard");
  return ai
    ? { ai, label: "Personalised by AI", text: goal.plan_rationale || "Ordered for your profile, then checked against the prerequisites." }
    : { ai, label: "Standard path", text: "Modules follow the prerequisite order, minus what the diagnostic recognised." };
}
