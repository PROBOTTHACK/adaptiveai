// "Why?" drawer view model (M9a): entries from GET /goals/{id}/decisions, newest first.

const PROVIDER = { groq: "Groq", gemini: "Gemini", mistral: "Mistral", openrouter: "OpenRouter", none: "fallback" };

/** Badge for who decided: the AI (with its provider) or a fixed rule. */
export function sourceBadge(entry) {
  if (!entry?.ai) return { label: "Rule", tone: "locked" };
  const name = String(entry.source || "").split("/")[0];
  return { label: `AI · ${PROVIDER[name] ?? name}`, tone: "lilac" };
}

/** "Dec 9, 14:05" in the learner's locale; "" for a missing date. */
export function shortDate(iso, locale) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString(locale, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

/** Tests vs. decisions: tone of the entry's dot on the timeline. */
export function entryTone(entry) {
  if (entry.kind?.startsWith("test_")) return /-> (passed|skipped)$/.test(entry.title) ? "bg-mastery" : "bg-ink-faint";
  if (["branch_prereq", "branch_micro", "reopen", "struggling"].includes(entry.kind)) return "bg-detour";
  if (entry.kind === "merge") return "bg-mastery";
  return "bg-accent";
}

/** Plain list of the entry's inputs: "Refreshers: HTML basics, CSS" ... */
export function inputLines(inputs = {}) {
  const label = { topic: "Topic", refreshers: "Refreshers", weak_subtopics: "Weak subtopics", summary: "Summary" };
  return Object.entries(inputs)
    .filter(([k, v]) => label[k] && v != null && v !== "" && !(Array.isArray(v) && !v.length))
    .map(([k, v]) => `${label[k]}: ${Array.isArray(v) ? v.join(", ") : v}`);
}

/** The newest entry's one-line summary for a collapsed "Why?" link. */
export function headline(entries) {
  const e = entries?.[0];
  return e ? e.rationale || e.title : "No decisions yet";
}
