# How to build AdaptiveAI Lite with Claude Code

Lite = 4 milestones (L1-L4), hand-written questions, LLM only for lesson text, no auth/Docker/Alembic/YouTube API. Built to fit a Claude Pro plan.

## 0. One-time setup
1. Install Claude Code (follow current instructions at docs.claude.com) and log in. Install Node 18+, Python 3.11+, Git.
2. API keys are OPTIONAL. The app runs fully in `LLM_MODE=mock` (template lessons, no network). Only if you want AI-written lessons
   later, get free-tier keys for **Groq, Google AI Studio (Gemini), OpenRouter, Mistral** (separate from your Claude Code login,
   which is only for building) and put them in `.env`. No YouTube key is needed (the app links to a YouTube search page). Never commit `.env`.
3. Create the repo:
   ```bash
   mkdir adaptiveai && cd adaptiveai && git init
   # unzip this package INTO the folder: CLAUDE.md, docs/, backend/, scripts/, .claude/, Makefile, .env.example ...
   cp .env.example .env
   python scripts/check_data.py          # should print: OK: 9 concepts, 45 questions
   git add . && git commit -m "Add project docs"
   claude
   ```
   Inside Claude Code, run `/model` and pick Sonnet (cheaper; use it for everything).
CLAUDE.md is auto-loaded by Claude Code every session — that is why it exists. Keep it short and current.
`.claude/settings.json` pre-approves safe commands (make, pytest, npm run, git add/commit) and blocks reading `.env`, `node_modules` and `archive_full_spec/`.

## 1. Kickoff prompt (optional, paste once; skip it if you're short on usage)
```
Read CLAUDE.md and docs/SPEC.md. Do not write code yet.
1) Summarize the project in 5 lines to confirm you understood the scope and the "LLM writes lessons only, code decides
   state transitions" rule.
2) List any ambiguities or risks in docs/SPEC.md (max 5) and propose fixes.
Wait for my reply.
```
Fix any gaps it finds in the docs themselves (so the docs stay the source of truth). Then go straight to L1.

## 2. Per-milestone loop (repeat for L1 ... L4)
1. `/clear` to start a fresh context (CLAUDE.md reloads automatically).
2. Type `/next` (builds the first unchecked milestone in docs/TASKS.md) or paste the milestone prompt below.
3. Run the app + tests yourself (`make test`). Don't trust "done" until you've seen it work.
4. Type `/wrap` (ticks docs/TASKS.md, updates "Current status" in CLAUDE.md, commits).
5. Move on. If a session gets long and sluggish, `/compact` or `/clear` and run `/next` again — it resumes from the docs.

### Milestone prompts
**L1 — Core engine + DB**
```
Implement Milestone L1 from docs/TASKS.md per docs/SPEC.md sections 1, 3, 4, 5. Scaffold backend/ (requirements.txt, config.py, db.py,
models.py) and engine/ (graph, grader, test_builder, path_builder, branching, pacing). Use backend/app/data/*.json as provided; do not
regenerate them. Write the branching tests FIRST (in-memory SQLite): fail react_data_fetching on js_fetch questions with js_fetch
skipped by the diagnostic -> branch for js_fetch and parent paused; pass the branch -> SAME parent back to in_progress; depth cap 2;
max 3 mini-modules; passed prerequisites never branch. Also test grader pass rule (>=70% overall, no concept <50%), test composition
without repeats, topological path, pacing, certificate eligibility. No API, no LLM, no frontend. Run make test until green, then commit.
```
**L2 — API + LLM lesson generator**
```
Implement Milestone L2 per docs/SPEC.md sections 6 and 7. Add schemas.py, routers.py, main.py, llm.py (mock + live fallback loop),
backend/providers.yaml, services/certificate.py (reportlab PDF + public_id), scripts/seed_demo.py. Never send correct answers before
submit. Write test_api_flow.py (TestClient, mock mode) proving acceptance A-D end to end, and test_llm.py with a fake transport
(429 -> next provider, invalid JSON -> repair -> next, all fail -> template, mock makes no network calls). Show me how to switch to live mode.
```
**L3 — Frontend**
```
Implement Milestone L3 per docs/SPEC.md section 8: frontend/ with Vite + React + Tailwind, one src/api.js, views Login, NewGoal,
Diagnostic, Path (progress/pacing on top, branch lanes under the paused item, "Gap found" banner, certificates), Module, Test,
Result, Verify. Simple and functional. Add a dev proxy or CORS so it talks to the API. Verify with `npm run build`; fix errors only.
Give me the exact commands to run API and web.
```
**L4 — Polish + README**
```
Implement Milestone L4: loading and friendly error states, README (setup, run, demo script), run through acceptance A-E in
docs/SPEC.md section 9 and report which pass, final make test, commit. Optional only if time remains: scripts/prewarm.py to
pre-generate lessons for all 9 concepts.
```

## 3. Handy prompts when things go wrong
- Bug: `Here is the failing test + last 15 lines of the traceback: <paste>. Find the root cause before changing anything, explain it in 2 lines, then fix it.`
- Scope creep: `Stop. That's out of scope per CLAUDE.md. Revert to the simplest version that meets the milestone.`
- Review: `Review the diff of this milestone against docs/SPEC.md. List deviations and bugs only.`
- Refactor safety: `Before refactoring, make sure tests cover the behavior; run them after.`
- Out of usage mid-milestone: wait for the reset, `/clear`, then `/next` (it will see the unchecked milestone and the git state and continue).

## 4. Practical tips
- **Docs are the source of truth.** If you change a decision, edit docs/SPEC.md first, then tell Claude Code to re-read the changed section.
- **Review the engine** (grader/branching). That's your project's core and what examiners will question.
- **Stay in mock mode while building**; try live mode only after L2, to see real AI lessons once, and for the final demo.
- **Save usage:** Sonnet only; one milestone per session; paste only failing test names and short tracebacks; don't ask Claude to re-explain
  or re-read files; keep CLAUDE.md short. L1 and L2 are the heaviest — if you hit the limit, wait for the reset and continue.
- **Commit after every milestone** so you can roll back (`git log`, `git checkout`).
- You must understand the code well enough to explain it in the viva. After each milestone ask Claude Code:
  "Explain what you built in this milestone as if I must present it to examiners, including the key design decisions." (Do this once per
  milestone at the end of the session — it's cheap.)

## 5. Rough timeline (adjust to your deadline and plan limits)
Aggressive: L1 + L2 on day 1, L3 + L4 on day 2. Relaxed on Pro: one milestone per sitting, finishing in 3-4 days.
Each milestone should fit in one session; if a session hits the usage limit, resume after the reset.

## 6. Demo flow (after L4)
`python scripts/seed_demo.py` -> log in as `demo` -> open the React path -> fail the data-fetching test on the Fetch questions ->
"Gap found: Fetch API" branch appears -> pass the mini-module -> you're back at the paused module -> pass -> certificate -> open /verify/<id>.

## 7. Mapping to your project report
Abstract/Problem/Objectives -> reuse from the proposal PDF (remove proctoring, RAG, Redis, vector DB, multi-provider rate-limit engine).
Design chapter -> docs/SPEC.md (sections 2-6) + state machine diagram of the branch/merge rules. Implementation -> milestones L1-L4.
Testing -> engine unit tests + acceptance criteria A-E. Future scope -> JWT auth, Docker/Postgres, YouTube API, LLM-generated question
banks, multi-provider router with rate limiting, more subjects, proctoring, RAG, gamification. The full original spec is in
archive_full_spec/ if you want to cite or restore any of those features.
