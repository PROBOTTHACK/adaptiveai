// Lesson view model: the server's lesson JSON (summary, key_points, snippets, practice) arranged as an intro,
// numbered sections and takeaways. Pure, so Node can test it.
const WORDS_PER_MINUTE = 200;

const words = (s) => (s.match(/\S+/g) ?? []).length;

/** Estimated reading time in whole minutes (at least 1). */
export function readMinutes(lesson) {
  const text = [
    lesson.summary,
    ...lesson.key_points,
    ...lesson.snippets.map((s) => s.explanation),
    lesson.practice?.description ?? "",
    ...(lesson.practice?.steps ?? []),
  ].join(" ");
  return Math.max(1, Math.ceil(words(text) / WORDS_PER_MINUTE));
}

/** First paragraph as the intro; a single-paragraph summary gives its first sentence instead. */
function splitSummary(summary) {
  const paras = summary
    .split(/\n{2,}/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (paras.length !== 1) return { intro: paras[0] ?? "", rest: paras.slice(1) };
  const sentences = paras[0].match(/[^.!?]+[.!?]+(\s+|$)|[^.!?]+$/g) ?? [paras[0]];
  const rest = sentences.slice(1).join("").trim();
  return { intro: sentences[0].trim(), rest: rest ? [rest] : [] };
}

/** {intro, sections: [{id, title, paragraphs, code?, steps?}], takeaways, minutes}. */
export function lessonOutline(lesson) {
  const { intro, rest } = splitSummary(lesson.summary);
  const sections = [];
  if (rest.length) sections.push({ id: "overview", title: "Overview", paragraphs: rest });
  lesson.snippets.forEach((s, i) =>
    sections.push({ id: `example-${i + 1}`, title: s.title, paragraphs: [s.explanation], code: { language: s.language, code: s.code } })
  );
  if (lesson.practice)
    sections.push({ id: "practice", title: lesson.practice.title, paragraphs: [lesson.practice.description], steps: lesson.practice.steps });
  return { intro, sections, takeaways: lesson.key_points, minutes: readMinutes(lesson) };
}
