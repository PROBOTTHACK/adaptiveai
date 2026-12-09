// Roadmap topics (M6): status chips, the study checklist, outcome copy. Pure functions, no imports.
// The server decides every status; these only describe it.

export const STATUS = {
  locked: { label: "Locked", tone: "locked" },
  pending_diagnostic: { label: "Ready to start", tone: "accent" },
  open: { label: "Learning", tone: "butter" },
  partial: { label: "Learning weak parts", tone: "butter" },
  paused: { label: "Paused: refresher first", tone: "detourSoft" },
  skipped: { label: "Skipped: you know it", tone: "mastery" },
  passed: { label: "Passed", tone: "mastery" },
};

/** Chip for a topic status (null for track goals, which have no topic states). */
export function statusChip(status) {
  return STATUS[status] ?? null;
}

/** A topic page can be opened unless the topic is locked (or the goal has no topic states). */
export function isOpenable(node) {
  return Boolean(node?.status) && node.status !== "locked";
}

export function isDone(status) {
  return status === "passed" || status === "skipped";
}

/** Subtopics to study, weak ones first and flagged. After a partial skip only weak subtopics are left to learn. */
export function checklist(node) {
  const weak = new Set((node?.weak_subtopics ?? []).map((w) => w.key));
  const rows = (node?.subtopics ?? []).map((s) => ({ ...s, weak: weak.has(s.key) }));
  const todo = node?.status === "partial" ? rows.filter((r) => r.weak) : rows;
  return [...todo.filter((r) => r.weak), ...todo.filter((r) => !r.weak)];
}

export function percent(score) {
  return `${Math.round((score ?? 0) * 100)}%`;
}

/** Headline for a submitted diagnostic or gate test. */
export function outcomeCopy(result) {
  const weak = (result?.weak_subtopics ?? []).map((w) => w.title);
  const next = result?.unlocked?.length ? ` ${result.unlocked.length === 1 ? "A new topic is" : `${result.unlocked.length} new topics are`} ready.` : "";
  if (result?.kind === "diagnostic") {
    if (result.outcome === "skipped") return { tone: "mastery", title: "You already know this topic", body: `It's marked as skipped.${next}` };
    if (result.outcome === "partial")
      return { tone: "accent", title: "You know most of it", body: `Only these parts are left to learn: ${weak.join(", ")}. Then take the topic test.` };
    return { tone: "detour", title: "Let's learn this topic", body: "The topic is open. Study the checklist, then take the topic test." };
  }
  if (result?.outcome === "passed") return { tone: "mastery", title: "Topic passed", body: `Well done.${next}` };
  return {
    tone: "detour",
    title: "Not passed yet",
    body: weak.length ? `Focus on ${weak.join(", ")}, then try again: you'll get new questions.` : "Review the topic, then try again: you'll get new questions.",
  };
}

/** Number of questions answered so far. */
export function answeredCount(questions, answers) {
  return (questions ?? []).filter((q) => answers?.[q.id] !== undefined).length;
}

/** Roadmap progress line from curriculum.progress. */
export function progressLabel(progress) {
  if (!progress) return null;
  if (progress.complete) return "Roadmap complete";
  return `${progress.done} of ${progress.total} topics done`;
}
