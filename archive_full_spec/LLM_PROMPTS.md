# LLM Prompts (used BY the app at runtime)

All calls: system prompt + user JSON payload. Output must be ONLY valid JSON matching the Pydantic schema.
Validate (JSON extraction + Pydantic + semantic checks); on failure retry once on the same model with the error appended,
then fall through to the next model in the router. Which model answers is decided by the router (docs/LLM_PROVIDERS.md),
NOT by the prompt code. Prompt code only passes a task name (`goal_parse`, `diagnostic`, `module`, `test`, `feedback`).

## Prompt rules for open-source models (they are less reliable at strict JSON than frontier models)
- One task per call, short prompts, and include one small example of the exact JSON shape.
- Ask for JSON only; use the provider's JSON mode where available (`response_format`), but ALSO parse tolerantly
  (strip code fences / leading text, extract the first balanced `{...}`).
- Keep outputs small: generate questions in batches of <=5, modules one concept at a time.
- Semantic validators in `llm/validators.py`: exactly 4 options, `correct_index` in 0..3, no duplicate options,
  every `concept_id` in the allowed list, non-empty explanation. Reject and retry/fall back if any check fails.
- Model quality varies across fallbacks, so cache aggressively (modules by concept+level, question banks by concept)
  and record `served_by` (provider/model) on cached content for debugging.

## Shared system preamble
"You are the content engine of AdaptiveAI, a tutoring platform. You output ONLY valid JSON, no prose, no markdown
fences. You never decide pass/fail or learner progression; you only produce content or questions as specified.
Every question you write MUST include `concept_ids` chosen ONLY from the provided allowed concept list."

## 1. Goal parsing + clarifying questions
Input: `{prompt, deadline, weekly_hours, available_decisions}` (decisions come from the graph, e.g. frontend framework).
Output: `{subject: "web_development", depth: "job_ready|exam_ready|hobby", clarifying_questions: [{id, question, options[]}]}`
MVP: if subject is not web development, return `{supported: false, message}` and the UI tells the user only web dev is supported.

## 2. Diagnostic question generation
Input: `{concepts: [{id, name}], questions_per_concept: 1-2, difficulty_mix}`
Output: `{questions: [{id, concept_ids[], type: "mcq", question, options[4], correct_index, explanation, difficulty}]}`
Rules: unambiguous, one correct answer, no trick questions, code snippets allowed in question text.
(Cache diagnostic question banks per concept; do not regenerate per user.)

## 3. Module generation
Input: `{concept: {id, name}, level: "beginner|intermediate", learner_goal, known_concepts[]}`
Output:
```json
{
  "title": "",
  "summary": "150-250 words, plain language",
  "key_points": ["", ""],
  "snippets": [{"language": "js", "title": "", "code": "", "explanation": ""}],
  "formulae": [],
  "practice": {"title": "", "description": "", "steps": [], "acceptance_checks": []},
  "video_search_queries": ["", ""]
}
```
Rules: snippets must be minimal and runnable; practice is a small project task completable in <=45 min.

## 4. Module test generation
Input: `{concept_ids[], focus_concepts[] (optional weak ones), n: 5, exclude_question_ids[]}`
Output: same question schema as diagnostic. If `focus_concepts` present, at least half the questions target them.
Store correct answers server-side only (TestAttempt.questions).

## 5. Feedback (optional, post-grading)
Input: `{wrong_questions[], concept_scores}` -> Output: `{feedback: "2-4 sentences, encouraging, specific"}`.
Grading itself is deterministic code (MCQ index compare) — NOT an LLM call.

## Mock mode
`LLM_MODE=mock` returns JSON from `backend/tests/fixtures/<prompt_name>.json`. Create fixtures for every prompt above,
including one test fixture where Fetch API questions are deliberately answerable-wrong, to demo branching.
