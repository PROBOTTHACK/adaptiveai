// Roadmap view model (M3): weekly rows, chips and summary for GET /goals/{id}/curriculum. Pure functions, no imports.

export const GOAL_TEXT_MIN = 3;
export const GOAL_TEXT_MAX = 300;

/** Trimmed goal text, or null when it can't be sent. */
export function goalText(text) {
  const t = String(text ?? "").trim();
  return t.length >= GOAL_TEXT_MIN && t.length <= GOAL_TEXT_MAX ? t : null;
}

/** Body for POST /goals (free-text roadmap goal). An empty deadline is left out: the text or 12 weeks decide. */
export function roadmapBody({ text, deadline, weekly, profile }) {
  const body = { goal_text: goalText(text), weekly_hours: Number(weekly), profile };
  if (deadline) body.deadline = deadline;
  return body;
}

/** Hours a node spends in each week it spans (spread evenly). */
export function hoursPerWeek(node) {
  const span = node.week_end - node.week_start + 1;
  return span > 0 ? node.est_hours / span : 0;
}

/** One row per week: nodes starting that week, nodes continuing from earlier, and the week's planned hours. */
export function weekRows(curriculum) {
  const byKey = Object.fromEntries((curriculum?.nodes ?? []).map((n) => [n.key, n]));
  return (curriculum?.weeks ?? []).map((w) => {
    const starts = w.starts.map((k) => byKey[k]).filter(Boolean);
    const continues = w.continues.map((k) => byKey[k]).filter(Boolean);
    const hours = [...starts, ...continues].reduce((sum, n) => sum + hoursPerWeek(n), 0);
    return { week: w.week, starts, continues, hours: Math.round(hours * 10) / 10 };
  });
}

/** Status chip for a roadmap goal card, from goal.curriculum_status. */
export function buildChip(status) {
  if (status === "building") return { label: "Building…", tone: "accent" };
  if (status === "failed") return { label: "Build failed", tone: "detourSoft" };
  return { label: "Roadmap", tone: "accent" };
}

/** Chips for a node card: kind and priority. */
export function nodeChips(node) {
  const chips = [];
  if (node.kind === "project") chips.push({ label: "Project", tone: "accent" });
  chips.push(node.priority === "must_have" ? { label: "Core", tone: "mastery" } : { label: "Optional", tone: "outline" });
  return chips;
}

/** "Weeks 4–6" / "Week 3". */
export function weekSpan(node) {
  if (!node.week_start) return "";
  return node.week_end > node.week_start ? `Weeks ${node.week_start}–${node.week_end}` : `Week ${node.week_start}`;
}

/** Where the roadmap came from, for the header chip. */
export function sourceLabel(source) {
  if (!source) return "Roadmap";
  if (source.startsWith("template:")) return "Standard roadmap";
  if (source.startsWith("learned:")) return "AI roadmap for this role (saved)";
  return `Built by AI (${source.split("/")[0]})`;
}

/** "In 4 of 6 sources" for a topic with evidence (counted on the server from web or sample sources), else null. */
export function evidenceLabel(node) {
  const e = node?.evidence;
  if (!e || !e.of) return null;
  return `In ${e.mentioned_in} of ${e.of} ${e.of === 1 ? "source" : "sources"}`;
}

/** Heading for the sources list: real search results, saved samples (mock mode), or nothing. */
export function sourcesLabel(curriculum) {
  const n = curriculum?.sources?.length ?? 0;
  if (!n || curriculum.evidence_kind === "none") return null;
  if (curriculum.evidence_kind === "sample") return `Sample sources (${n}): examples bundled with the app, not live search`;
  return `Based on ${n} job descriptions and roadmaps`;
}

/** Only http(s) links are rendered. */
export function safeUrl(url) {
  return /^https?:\/\//i.test(String(url ?? "")) ? url : null;
}

/** Header numbers: topics, core topics, hours and weeks. */
export function roadmapSummary(curriculum) {
  const nodes = curriculum?.nodes ?? [];
  const core = nodes.filter((n) => n.priority === "must_have").length;
  const hours = Math.round(nodes.reduce((s, n) => s + n.est_hours, 0));
  return { topics: nodes.length, core, hours, weeks: (curriculum?.weeks ?? []).length };
}
