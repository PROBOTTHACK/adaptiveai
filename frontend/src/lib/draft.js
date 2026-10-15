// In-progress assessment draft in sessionStorage (one per tab), so a page refresh doesn't lose selected answers.
// Stored: the attempt as the server sent it (answer-stripped questions), selected option indices and the current question.
// Never stored: answer keys, explanations, scores or outcomes. The server alone grades; a draft is only a convenience and
// is validated against its own attempt on load. Every storage access tolerates a missing or throwing storage.
export const DRAFT_KEY = "adaptiveai:assessment-draft";
const VERSION = 1;
const QUESTION_FIELDS = ["id", "concept_id", "question", "options"];
const META_FIELDS = ["title", "conceptId", "kind", "depth", "refresherFor"];

export function sessionStore() {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

const pick = (obj, fields) => Object.fromEntries(fields.filter((f) => obj?.[f] !== undefined).map((f) => [f, obj[f]]));

const validQuestion = (q) =>
  q && typeof q.id === "string" && typeof q.question === "string" && Array.isArray(q.options) && q.options.every((o) => typeof o === "string");

/** Only answers to this attempt's questions, as an in-range option index. */
export function validAnswers(questions, answers) {
  const byId = new Map(questions.map((q) => [q.id, q]));
  const out = {};
  for (const [id, i] of Object.entries(answers ?? {})) {
    const q = byId.get(id);
    if (q && Number.isInteger(i) && i >= 0 && i < q.options.length) out[id] = i;
  }
  return out;
}

export function makeDraft({ userId, goalId, itemId, attempt, meta, answers, idx = 0 }) {
  const questions = attempt.questions.map((q) => pick(q, QUESTION_FIELDS));
  return {
    v: VERSION,
    userId,
    goalId,
    itemId,
    attempt: { attempt_id: attempt.attempt_id, questions },
    meta: pick(meta, META_FIELDS),
    answers: validAnswers(questions, answers),
    idx: Number.isInteger(idx) ? Math.min(Math.max(idx, 0), Math.max(questions.length - 1, 0)) : 0,
  };
}

export function saveDraft(store, draft) {
  try {
    store.setItem(DRAFT_KEY, JSON.stringify(draft));
    return true;
  } catch {
    return false;
  }
}

/** The stored draft if it is well-formed and belongs to userId; otherwise null. Answers are re-validated. */
export function loadDraft(store, userId) {
  let d;
  try {
    d = JSON.parse(store.getItem(DRAFT_KEY));
  } catch {
    return null;
  }
  const qs = d?.attempt?.questions;
  if (d?.v !== VERSION || userId == null || d.userId !== userId || !Number.isInteger(d.attempt?.attempt_id)) return null;
  if (!Number.isInteger(d.itemId) || !Array.isArray(qs) || qs.length === 0 || !qs.every(validQuestion)) return null;
  return makeDraft(d);
}

/** Draft for exactly this user's attempt, else null. */
export function draftFor(store, userId, attemptId) {
  const d = loadDraft(store, userId);
  return d && d.attempt.attempt_id === attemptId ? d : null;
}

/** Remove the draft only if it belongs to this attempt (a newer attempt's draft is left alone). */
export function clearDraft(store, attemptId) {
  try {
    const d = JSON.parse(store.getItem(DRAFT_KEY));
    if (d?.attempt?.attempt_id === attemptId) store.removeItem(DRAFT_KEY);
  } catch {
    /* storage unavailable or corrupt: nothing to clear */
  }
}

/** Failure kinds where the server has confirmed the attempt is finished, so the draft can go. */
export const CONFIRMED_KINDS = new Set(["already_graded", "stale"]);
