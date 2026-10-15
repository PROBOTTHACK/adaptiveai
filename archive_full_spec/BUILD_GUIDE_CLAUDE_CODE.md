# How to build AdaptiveAI with Claude Code

## 0. One-time setup
1. Install Claude Code (follow current instructions at docs.claude.com) and log in. Install Node 18+, Python 3.11+, Git.
2. Get free-tier API keys for the models your *app* uses at runtime: **Groq, Google AI Studio (Gemini), OpenRouter, Mistral**
   (separate from your Claude Code login, which is only for building). Optional: YouTube Data API key (Google Cloud Console).
   Put them in `.env` (see docs/LLM_PROVIDERS.md). Never commit `.env`.
3. Create the repo:
   ```bash
   mkdir adaptiveai && cd adaptiveai && git init
   # copy CLAUDE.md and docs/ from this package into the repo root
   cp .env.example .env   # later, after M0 creates it
   git add . && git commit -m "Add project docs"
   claude
   ```
CLAUDE.md is auto-loaded by Claude Code every session — that is why it exists. Keep it short and current.

## 1. Kickoff prompt (paste once, in plan mode: press Shift+Tab until it says plan mode)
```
Read CLAUDE.md and everything in docs/. Do not write code yet.
1) Summarize the project in 5 lines to confirm you understood the scope and the "LLM generates content, code decides
   state transitions" rule.
2) List any ambiguities or risks you see in docs/ARCHITECTURE.md and docs/PRD.md and propose fixes.
3) Propose a concrete plan for Milestone 0 only.
Wait for my approval before implementing.
```
Fix any gaps it finds in the docs themselves (so the docs stay the source of truth), then approve.

## 2. Per-milestone loop (repeat for M0 ... M8)
1. `/clear` to start a fresh context (docs + CLAUDE.md reload automatically).
2. Paste the milestone prompt below. Stay in plan mode first, review the plan, then let it implement.
3. Run the app + tests yourself. Don't trust "done" until you've seen it work.
4. Ask: "Update docs/TASKS.md and the Current status section in CLAUDE.md, then commit."
5. Move on. If a session gets long and sluggish, `/compact` or `/clear` and restart from the docs.

### Milestone prompts
**M0**
```
Implement Milestone 0 from docs/TASKS.md exactly per CLAUDE.md. Create backend/ (FastAPI, health endpoint, pytest with one
passing test, requirements.txt, .env.example) and frontend/ (Vite + React + Tailwind showing a placeholder page that calls
/health). Give me the exact commands to run both. Then commit.
```
**M1**
```
Implement Milestone 1. Create the full web-dev knowledge graph JSON per docs/DATA_MODEL.md (~20-25 concepts, clusters,
correct prerequisites, no cycles). Implement engine/graph.py, grader.py, path_builder.py per docs/ARCHITECTURE.md and the
rules in docs/PRD.md. Write thorough pytest unit tests including: cycle detection on the graph, grading with per-concept
scores, pass rule (>=70% overall and no concept <50%), path skips concepts with confidence >=0.8. No LLM, no DB yet.
```
**M2**
```
Implement Milestone 2 exactly per docs/LLM_PROVIDERS.md and docs/LLM_PROMPTS.md. Build the multi-provider router: adapters
(openai_compat for Groq/OpenRouter/Mistral, gemini), providers.yaml loader, tier-major fallback (all providers' tier-1 model
in order, then tier-2, etc.), per-model rate limiter with global min gap and concurrency cap, cooldowns on 429 honoring
Retry-After, key rotation, JSON extraction + Pydantic + semantic validators, call log, and LLM_MODE=mock with fixtures.
Write the tests FIRST using fake adapters (no network): fallback on 429/timeout/invalid JSON, tier order, cooldown skipping,
limiter spacing with a fake clock, all-models-fail -> LLMUnavailable. Then add a tiny manual script `scripts/llm_smoke.py`
that makes one real call per configured provider so I can check my keys. Never hardcode model IDs or limits.
```
**M3**
```
Implement Milestone 3: SQLAlchemy models per docs/DATA_MODEL.md, Alembic migration, JWT register/login, and frontend
Login/Register pages with an api.js client that attaches the token. Add tests for auth.
```
**M4**
```
Implement Milestone 4: goal -> clarifying questions -> diagnostic -> concept confidences -> path creation, backend endpoints
and frontend pages per docs/ARCHITECTURE.md. Never send correct answers to the client. Use LLM_MODE=mock by default; show me
how to switch to live mode.
```
**M5**
```
Implement Milestone 5: module generation with DB caching by (concept_id, level), a scripts/prewarm_content.py that pre-generates
and caches modules + question banks for the whole web-dev graph (slow, respecting the limiter), services/youtube.py with DB cache and the
search-URL fallback when no key is set, ModuleView and TestView and ResultView pages, and the test submit endpoint using
grader.py. On pass, unlock the next item. Branching comes in M6 — for now a fail just allows retry with new questions.
```
**M6 (the core)**
```
Implement Milestone 6: engine/branching.py exactly per the state machine in docs/ARCHITECTURE.md. FIRST write the unit
tests: fail React data-fetching test with Fetch API wrong -> branch created for js_fetch_api; pass branch -> parent item
returns to in_progress; nested branch depth cap of 2; max 3 mini-modules; already-mastered prerequisites don't trigger
branches. Then implement until tests pass, wire into the submit endpoint, and update PathView to show branch lanes and a
"gap found" banner.
```
**M7**
```
Implement Milestone 7: dashboard (progress, pacing per docs/PRD.md, active branches), certificate issuing when all
concepts in a cluster are mastered, reportlab PDF with unique public_id, public /verify/<public_id> page, certificates list.
```
**M8**
```
Implement Milestone 8: loading/error states, a seed script that creates a demo user with a path ready to demo branching,
README with setup + demo script, Docker Compose (backend, frontend, postgres). Verify acceptance criteria A-E in docs/PRD.md
and report which pass.
```

## 3. Handy prompts when things go wrong
- Bug: `Here is the error: <paste>. Find the root cause before changing anything, explain it, then fix it and add a test that would have caught it.`
- Scope creep: `Stop. That's out of scope per CLAUDE.md. Revert to the simplest version that meets the milestone.`
- Review: `Review the diff of this milestone against docs/PRD.md and ARCHITECTURE.md. List deviations and bugs only.`
- Refactor safety: `Before refactoring, make sure tests cover the behavior; run them after.`

## 4. Practical tips
- **Docs are the source of truth.** If you change a decision, edit the doc first, then tell Claude Code to re-read it.
- **Review everything on the engine** (grader/branching). That's your project's core and what examiners will question.
- **Use mock mode while building**; test against the real API only for M2 sanity, M5 module quality, and the final demo.
- **Free-tier hygiene:** cache generated content, run `prewarm_content.py` BEFORE demos/viva, cap tokens per call, keep one
  uvicorn worker, and check the LLMCallLog to see which providers are actually serving requests.
- **Commit after every milestone** so you can roll back (`git log`, `git checkout`).
- You must understand the code well enough to explain it in the viva. After each milestone ask Claude Code:
  "Explain what you built in this milestone as if I must present it to examiners, including the key design decisions."

## 5. Rough timeline (adjust to your deadline)
M0-M2: week 1 · M3-M4: week 2 · M5: week 3 · M6: week 4 · M7: week 5 · M8 + report + demo video: week 6.

## 6. Mapping to your project report
Abstract/Problem/Objectives -> reuse from the proposal PDF (remove proctoring, RAG, Redis, Qdrant).
Design chapter -> ARCHITECTURE.md + DATA_MODEL.md + state machine diagram. Implementation -> milestones.
Testing -> engine unit tests + acceptance criteria A-E. Future scope -> proctoring, RAG, more subjects, gamification.
