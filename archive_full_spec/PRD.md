# PRD — AdaptiveAI MVP

## Goal
A learner can go from "I want to learn web dev by <date>" to earning a "React Mastery" certificate, with the
system detecting and fixing prerequisite gaps automatically along the way.

## Users
Self-learners / students. One role only (learner). No admin UI in MVP.

## User stories
1. Sign up / log in.
2. Enter a goal prompt + deadline; answer 1-2 clarifying questions (e.g. frontend framework).
3. Take a ~10-question diagnostic; see per-concept confidence.
4. See a personalized path (list of modules, with done / current / locked / branch states).
5. Open a module: summary, code snippets, 2-3 YouTube videos, a practice task.
6. Take the module test; get result with per-concept breakdown.
7. On pass -> next module unlocks.
8. On weak prerequisite -> see "We found a gap in X" and a branch of 1-3 mini-modules appears; completing it
   returns me to the paused module.
9. Dashboard: overall progress, deadline pace (on track / behind), active branches, certificates.
10. Earn a certificate when a cluster is mastered; download PDF; public verify link.

## Out of scope
Proctoring, RAG/vector DB, other subjects, social features, payments, admin tools, mobile app.

## Acceptance criteria (demo-able)
- A. Fresh user completes diagnostic and gets a path that SKIPS concepts they scored high on.
- B. Deliberately failing the React data-fetching test with wrong Fetch API answers spawns a Fetch API branch.
- C. Passing the branch returns the user to the paused React module (not the start).
- D. Completing all React-cluster modules issues a certificate with a unique ID; /verify/<id> shows it as valid.
- E. Works with `LLM_MODE=mock` and with `LLM_MODE=live` using real provider keys.
- F. Resilience: if the first provider/model is rate-limited or fails (simulate by disabling its key), the request
  still succeeds via the next fallback, and the learner never sees a raw provider error (only a friendly retry message
  if ALL models are exhausted).

## Rules (defaults, tweakable in `backend/app/config.py`)
- Module test: 5 questions. PASS = >=70% overall AND no tagged concept below 50%.
- A concept scoring <50% in a test, that is a PREREQUISITE of the module's concept and not already mastered,
  triggers a branch. Max branch nesting depth = 2. Max 3 mini-modules per branch.
- Concept "mastered" = passed a test where it appeared with >=70% concept score.
- Diagnostic confidence >=0.8 for a concept => skipped in the path.
- Deadline pacing: remaining modules / remaining days vs learner's weekly capacity -> on track / behind.
