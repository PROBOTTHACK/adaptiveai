// Assessment draft: restored per user + attempt, never holds answer keys or grades, survives bad storage.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { CONFIRMED_KINDS, DRAFT_KEY, clearDraft, draftFor, loadDraft, makeDraft, saveDraft, validAnswers } from "./draft.js";

function memory() {
  const m = new Map();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k), raw: m };
}
const q = (id, n = 4) => ({ id, concept_id: "js_fetch", question: `Q ${id}?`, options: Array.from({ length: n }, (_, i) => `o${i}`) });
const ATTEMPT = { attempt_id: 41, questions: [q("js_fetch_1"), q("js_fetch_2"), q("react_hooks_3")] };
const base = (over = {}) => ({ userId: 7, goalId: 3, itemId: 12, attempt: ATTEMPT, meta: { title: "Data Fetching" }, answers: {}, idx: 0, ...over });
let store;
beforeEach(() => (store = memory()));

test("a saved draft is restored after a 'refresh' for the same user and attempt", () => {
  saveDraft(store, makeDraft(base({ answers: { js_fetch_1: 2, react_hooks_3: 0 }, idx: 2 })));
  const d = draftFor(store, 7, 41);
  assert.deepEqual(d.answers, { js_fetch_1: 2, react_hooks_3: 0 });
  assert.equal(d.idx, 2);
  assert.equal(d.itemId, 12);
  assert.equal(d.goalId, 3);
  assert.deepEqual(d.attempt, ATTEMPT);
  assert.deepEqual(d.meta, { title: "Data Fetching" });
});

test("scoped: another attempt or another user gets nothing", () => {
  saveDraft(store, makeDraft(base({ answers: { js_fetch_1: 1 } })));
  assert.equal(draftFor(store, 7, 42), null);
  assert.equal(draftFor(store, 8, 41), null);
  assert.equal(loadDraft(store, null), null);
});

test("never stores answer keys, explanations, scores or outcomes, even if handed them", () => {
  const leaky = {
    attempt_id: 41,
    questions: ATTEMPT.questions.map((x) => ({ ...x, correct_index: 1, explanation: "because" })),
    overall: 1,
  };
  saveDraft(store, makeDraft(base({ attempt: leaky, meta: { title: "t", passed: true, outcome: "advance" } })));
  const raw = store.raw.get(DRAFT_KEY);
  for (const word of ["correct_index", "explanation", "because", "overall", "passed", "outcome", "concept_scores"]) {
    assert.ok(!raw.includes(word), `draft must not contain ${word}`);
  }
});

test("restored answers are re-validated against the attempt's own questions", () => {
  assert.deepEqual(validAnswers(ATTEMPT.questions, { js_fetch_1: 3, js_fetch_2: 4, react_hooks_3: -1, other_9: 0, x: "1" }), { js_fetch_1: 3 });
  store.setItem(DRAFT_KEY, JSON.stringify({ ...makeDraft(base()), answers: { js_fetch_1: 1.5, js_fetch_2: 1, nope: 2 }, idx: 99 }));
  const d = draftFor(store, 7, 41);
  assert.deepEqual(d.answers, { js_fetch_2: 1 });
  assert.equal(d.idx, 2); // clamped into range
});

test("corrupt, foreign or old-format drafts are ignored", () => {
  for (const bad of ["{not json", "null", JSON.stringify({ v: 0 }), JSON.stringify({ ...makeDraft(base()), attempt: { attempt_id: 41, questions: [] } }),
    JSON.stringify({ ...makeDraft(base()), attempt: { attempt_id: "41", questions: ATTEMPT.questions } }),
    JSON.stringify({ ...makeDraft(base()), attempt: { attempt_id: 41, questions: [{ id: 1, options: "abc" }] } })]) {
    store.setItem(DRAFT_KEY, bad);
    assert.equal(loadDraft(store, 7), null, bad);
  }
});

test("clearDraft removes only this attempt's draft", () => {
  saveDraft(store, makeDraft(base()));
  clearDraft(store, 40); // an older attempt finishing must not wipe the newer draft
  assert.ok(draftFor(store, 7, 41));
  clearDraft(store, 41);
  assert.equal(store.getItem(DRAFT_KEY), null);
});

test("storage that throws (private mode, quota, disabled) never breaks the assessment", () => {
  const broken = { getItem: () => { throw new Error("denied"); }, setItem: () => { throw new Error("quota"); }, removeItem: () => { throw new Error("denied"); } };
  assert.equal(saveDraft(broken, makeDraft(base())), false);
  assert.equal(loadDraft(broken, 7), null);
  assert.doesNotThrow(() => clearDraft(broken, 41));
  assert.equal(saveDraft(null, makeDraft(base())), false);
  assert.equal(loadDraft(null, 7), null);
  assert.doesNotThrow(() => clearDraft(null, 41));
});

test("only server-confirmed failures end a draft; uncertain and rejected keep it", () => {
  assert.deepEqual([...CONFIRMED_KINDS].sort(), ["already_graded", "stale"]);
  assert.equal(CONFIRMED_KINDS.has("uncertain"), false);
  assert.equal(CONFIRMED_KINDS.has("rejected"), false);
});
