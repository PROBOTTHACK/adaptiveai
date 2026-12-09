// Roadmap lesson view model (M7): the topic's lesson list, the 80% gate copy, sources and the video link. Pure.
const KIND = { lesson: "Lesson", practice: "Practice", project: "Mini-project", review: "Review" };

/** Rows for the topic's lesson list. */
export function lessonRows(syllabus) {
  return (syllabus?.lessons ?? []).map((x) => ({
    key: x.key,
    title: x.title,
    day: x.day_index,
    minutes: x.est_minutes,
    kind: KIND[x.kind] ?? "Lesson",
    subtopic: x.subtopic_title ?? null,
    done: Boolean(x.done),
    started: Boolean(x.started),
  }));
}

/** The first lesson not yet done (null when all are). */
export function nextLessonKey(syllabus) {
  return (syllabus?.lessons ?? []).find((x) => !x.done)?.key ?? null;
}

/** "3 of 5 lessons done: the topic test opens at 4." */
export function gateText(counts) {
  if (!counts || !counts.total) return "";
  const done = `${counts.done} of ${counts.total} ${counts.total === 1 ? "lesson" : "lessons"} done`;
  return counts.done >= counts.gate_at ? `${done}: the topic test is open.` : `${done}: the topic test opens at ${counts.gate_at}.`;
}

/** Share of the gate reached, 0..1 (for a meter). */
export function gateShare(counts) {
  if (!counts?.gate_at) return 0;
  return Math.min(1, counts.done / counts.gate_at);
}

const isHttp = (url) => /^https?:\/\//i.test(String(url ?? ""));

/** Sources with a safe http(s) link; the rest are dropped. */
export function sourceList(sources) {
  return (sources ?? [])
    .filter((s) => isHttp(s?.url))
    .map((s) => {
      let host = "";
      try {
        host = new URL(s.url).hostname.replace(/^www\./, "");
      } catch {
        host = "";
      }
      return { title: s.title || host || s.url, url: s.url, host, contributed: s.contributed ?? "" };
    });
}

/** Copy for the grounded / not grounded notice. */
export function groundingCopy(lesson) {
  if (lesson?.grounded)
    return { tone: "mastery", title: "Written from the sources below", body: "Check anything important against them." };
  if (lesson?.served_by === "mock" || lesson?.served_by === "template")
    return {
      tone: "detour",
      title: "Not grounded in sources",
      body: "This is an outline built from the lesson's goals. Use the video link and your own reading to fill it in.",
    };
  return { tone: "detour", title: "Not grounded in sources", body: "No web sources were found, so this was written from the model's own knowledge. Double-check the details." };
}

/** Only a YouTube search link is allowed out. */
export function videoHref(link) {
  return /^https:\/\/www\.youtube\.com\/results\?search_query=/.test(String(link ?? "")) ? link : null;
}
