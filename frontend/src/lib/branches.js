// Remedial branches (M8a): copy for the Path Controller's decision after a topic test, the paused notice, item chips
// and the refresher result. Pure; the server decides every action.
const KIND = { prereq: "Earlier topic", subtopic: "Weak spot", new: "New concept", review: "Review" };

/** "Earlier topic" / "Weak spot" / "New concept" / "Review". */
export function itemKind(item) {
  return KIND[item?.kind] ?? "Refresher";
}

const list = (items) => (items ?? []).map((i) => i.title).join(", ");

/** Callout copy for the action chosen after a topic test (null when there is nothing extra to say). */
export function actionCopy(result) {
  const items = result?.branch ?? [];
  switch (result?.action) {
    case "branch_prereq":
    case "branch_micro":
      return {
        tone: "detour",
        title: items.length === 1 ? `Fix ${items[0].title} first` : `Fix these first: ${list(items)}`,
        body: result.learner_note || "Do the short refresher, then come back: the topic test waits for you.",
      };
    case "retry":
      return { tone: "accent", title: "So close", body: "Nothing in particular is weak. Try the topic test again: you'll get new questions." };
    case "retry_with_focus":
      return { tone: "accent", title: "Focus on your weak spots", body: "Their lessons are listed again. Review them, then retake the test." };
    default:
      return null;
  }
}

/** Notice for a paused topic. */
export function pausedText(items) {
  if (!items?.length) return "";
  return `This topic waits until you finish ${items.length === 1 ? "this refresher" : `these ${items.length} refreshers`}: ${list(items)}.`;
}

/** What happened after a refresher test. */
export function refresherCopy(result) {
  if (!result) return null;
  if (!result.passed) return { tone: "detour", title: "Not yet", body: "Read the refresher again, then retry: you'll get new questions." };
  const merged = result.merged ?? [];
  return {
    tone: "mastery",
    title: "Refresher done",
    body: merged.length ? `Back to ${list(merged)}: retake the topic test when you're ready.` : "Nice. Another refresher is still waiting on this topic.",
  };
}
