// Intent box (M9b): helpers for "tell Adaptive AI what you need". The server proposes one action; nothing happens
// until the learner confirms it.

export const MAX_TEXT = 300;
export const DEFAULT_EXAMPLES = ["I only have 5 hours a week now", "Why am I on this detour?", "Redo my plan"];

const LABEL = {
  open: { label: "Open the topic", icon: "ArrowRight" },
  test_out: { label: "Take the test-out", icon: "Skip" },
  explain: { label: "Show why", icon: "Info" },
  set_weekly_hours: { label: "Change my hours", icon: "Clock" },
  replan: { label: "Get a re-plan", icon: "Calendar" },
};

/** The confirm button for a proposed action: {label, icon} (icon = a name in ui/icons.jsx). */
export const confirmAction = (action) => LABEL[action] ?? { label: "Do it", icon: "Check" };

/** True when the text can be sent (not blank, not too long). */
export function canAsk(text) {
  const t = (text ?? "").trim();
  return t.length > 0 && t.length <= MAX_TEXT;
}

/** What the screen does after a confirmed action. */
export function afterConfirm(resp) {
  if (!resp) return { kind: "none" };
  if (resp.navigate) return { kind: "navigate", nodeId: resp.navigate };
  if (resp.why) return { kind: "why", nodeId: resp.why.node_id ?? null };
  if (resp.action === "replan") return { kind: "replan", message: resp.message };
  if (resp.action === "set_weekly_hours") return { kind: "hours", message: resp.message };
  return { kind: "none" };
}

/** Who understood the request: a model (by provider) or the keyword rules. */
export const understoodBy = (source) => (!source || source === "heuristic" ? "Matched by keywords" : `Understood by ${source}`);

/** The example chips: the server's list for this roadmap, else `fallback`, else the generic ones. */
export function examplesFor(list, fallback = DEFAULT_EXAMPLES) {
  return Array.isArray(list) && list.length ? list.slice(0, 4) : fallback;
}
