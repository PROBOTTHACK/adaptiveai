# Architecture

## Overview
React SPA -> FastAPI REST API -> (SQLAlchemy DB) + (LLM router -> Groq / Gemini / OpenRouter / Mistral) + (YouTube client).
No Redis, no vector DB. Branch bookmark state lives in the DB.

## Backend layout
```
backend/app/
  main.py            FastAPI app, routers
  config.py          thresholds, env vars
  db.py, models.py   SQLAlchemy
  schemas.py         Pydantic I/O
  auth.py            JWT auth
  routers/           auth, goals, diagnostic, path, modules, tests, certificates, dashboard
  engine/
    graph.py         load/query webdev_graph.json (prereqs, clusters)
    path_builder.py  diagnostic scores -> ordered main path
    grader.py        score a test attempt -> per-concept scores + pass/fail
    branching.py     gap detection, branch spawn, merge-back (STATE MACHINE)
    pacing.py        deadline pacing
  llm/                 (full spec in docs/LLM_PROVIDERS.md)
    router.py        single entry point: fallback order, retries, validation, logging, mock mode
    providers.yaml   providers, model tiers, rate limits, pauses (config, not code)
    adapters/        openai_compat.py (Groq, OpenRouter, Mistral), gemini.py
    limiter.py       per-model rate limiter + global pacing + concurrency cap
    cooldown.py      temporary blocklist for rate-limited / failing models
    validators.py    JSON extraction + semantic checks (e.g. correct_index valid)
    prompts.py       prompt templates (see docs/LLM_PROMPTS.md)
  services/
    youtube.py       search + cache
    certificates.py  PDF + verify ID
  data/webdev_graph.json
backend/tests/ (fixtures/, test_engine_*.py, test_api_*.py)
```

## State machine (engine/branching.py)
A learner's path is a stack-based structure:
- `PathItem` has status: `locked | available | in_progress | passed | paused`.
- Main path items are ordered. A branch is a list of PathItems with `parent_item_id` (the paused item) and `depth`.

Flow on test submit:
1. grader -> `{overall, concept_scores, passed}`
2. if passed: mark item `passed`; mark its concepts mastered; unlock next item;
   if item is last of a branch -> **merge**: set parent item back to `in_progress`, branch status `resolved`.
3. if not passed: `gaps = prereq concepts with score < 0.5 and not mastered`
   - if gaps and depth < 2: mark current item `paused`, create Branch(parent=item, concepts=gaps[:3]) with mini-modules, set first mini-module `available`.
   - else: keep item `in_progress`, allow retake (new question set), show weak concepts.
4. Merge returns the learner to the SAME parent item; retake its test (new questions emphasizing the previously weak concepts).

## API (REST, JSON, JWT bearer)
- POST /auth/register, POST /auth/login
- POST /goals  {prompt, deadline, weekly_hours} -> goal + clarifying questions
- POST /goals/{id}/answers  {answers} -> structured goal
- POST /goals/{id}/diagnostic/start -> questions (no answers exposed)
- POST /goals/{id}/diagnostic/submit {answers} -> concept confidences + path
- GET  /goals/{id}/path -> main path + branches with statuses
- GET  /items/{item_id}/module -> module content (generated or cached)
- POST /items/{item_id}/test/start -> questions
- POST /items/{item_id}/test/submit {answers} -> result + next state (advance | branch | retry)
- GET  /dashboard -> progress, pacing, active branches, certificates
- GET  /certificates, GET /certificates/{id}/pdf, GET /verify/{public_id} (public, no auth)

Never return correct answers to the client before submission.

## Frontend pages
Login/Register, NewGoal (prompt+deadline+clarifying Qs), Diagnostic, PathView (tree with branch lanes),
ModuleView, TestView, ResultView, Dashboard, Certificates, VerifyPage (public).
