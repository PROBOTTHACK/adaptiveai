// Learner Monitor view model (M8b): pace badge, struggle heat, engagement, coach action and re-plan copy. Pure.
const PACE = {
  ahead: { label: "Ahead of plan", tone: "mastery" },
  on_track: { label: "On track", tone: "accent" },
  behind: { label: "Behind plan", tone: "detour" },
};

/** Badge for the pace status. */
export function paceBadge(pace) {
  return PACE[pace?.status] ?? PACE.on_track;
}

/** "12 of 30 planned hours done · behind for 8 days". */
export function paceLine(pace) {
  if (!pace) return "";
  const hours = (h) => `${Math.round(h * 10) / 10}`;
  const base = pace.planned_hours >= 1 ? `${hours(pace.done_hours)} of ${hours(pace.planned_hours)} planned hours done` : "Just getting started";
  return pace.behind_days > 0 ? `${base} · behind for ${pace.behind_days} ${pace.behind_days === 1 ? "day" : "days"}` : base;
}

/** Heat level for a struggle score: high (struggling), medium, low. */
export function heat(score) {
  if (score >= 0.6) return { level: "high", tone: "detour", label: "Struggling" };
  if (score >= 0.3) return { level: "medium", tone: "butter", label: "Some effort" };
  return { level: "low", tone: "mint", label: "Fine" };
}

/** "Active 3 of the last 7 days". */
export function engagementText(engagement) {
  const days = Math.round((engagement ?? 0) * 7);
  return `Active ${days} of the last 7 days`;
}

const ACTIONS = {
  add_review_day: "Suggestion: add a review day",
  slow_down: "Suggestion: slow down a little",
  compress: "Suggestion: shorter, more frequent sessions",
  drop_optional: "Suggestion: drop optional topics",
  none: "",
};

/** Label for the coach's suggested action ("" for none). */
export function actionLabel(action) {
  return ACTIONS[action] ?? "";
}

/** The re-plan card's summary sentence. */
export function replanText(offer) {
  if (!offer) return "";
  const dropped = offer.dropped ?? [];
  const what = dropped.length ? `Drop ${dropped.length === 1 ? "1 optional topic" : `${dropped.length} optional topics`} (${dropped.join(", ")})` : "Reorder the remaining topics";
  const fit = offer.fits ? `and finish by week ${offer.ends_week}, within your deadline.` : `and finish by week ${offer.ends_week} (your deadline is week ${offer.deadline_week}: it still needs more time).`;
  return `${what} ${fit} Core topics and your progress stay.`;
}
