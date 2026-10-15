# AdaptiveAI Lite — read this first (keep it short)

Adaptive learning MVP: learner picks a goal (a cluster, e.g. "React Mastery") + deadline -> 1 question/concept diagnostic ->
path of modules -> each module ends with a 5-question test. Pass = next module. Fail on a prerequisite concept ->
a remediation BRANCH is spawned; finishing it MERGES back to the paused module. Mastering a cluster -> verifiable certificate.

Full spec: `docs/SPEC.md` (read once per session, only the parts you need). Milestones: `docs/TASKS.md`.
`archive_full_spec/` is the old big spec. DO NOT read it unless I ask.

## Scope (do not exceed; if something seems to need more, ask)
IN: name-only login, goal+deadline, diagnostic, path, modules, tests, branch/merge, pacing, certificate (PDF + verify), simple UI.
OUT: JWT/passwords, Alembic, Docker, Postgres, Redis, vector DB, rate-limit engine, provider key rotation, YouTube API,
clarifying questions, gamification, proctoring, more subjects.

## Stack
FastAPI + SQLAlchemy (SQLite, `create_all`) in `backend/`; React + Vite + Tailwind in `frontend/`; reportlab for PDF; httpx for LLM.

## Rules
1. State transitions (pass/fail/branch/merge) are plain deterministic Python in `backend/app/engine/`. LLM never decides them.
2. Questions are HAND-WRITTEN in `backend/app/data/question_bank.json`. The LLM generates ONLY module lesson content
   (`llm.py`), cached in DB per concept. Mock mode returns a template lesson; tests always run mock.
3. Never send correct answers to the client before submission.
4. All env/keys via `.env` (see `.env.example`); never commit it. No new dependencies beyond SPEC unless I approve.

## How to work (token-efficient — important)
- Do ONE milestone per session. Start with `/next`. Finish with `/wrap`. Don't start the next milestone.
- Don't plan at length: a 5-line plan, then implement. Don't ask permission for things the spec already decides.
- Don't re-read files you just wrote. Don't `ls -R` / cat large files; use Grep or read line ranges.
- Write tests together with the code, run with `make test` (quiet output). Fix failures from the short traceback first.
- Run `make check` after touching data files. Never paste huge logs; show only failing lines.
- Batch edits: write whole files in one go rather than many tiny edits. Keep modules small and simple.
- Final message: max 5 lines (what works, how to run, what's next). No recaps of steps.

## Commands
`make test` · `make check` · `make api` (uvicorn, 1 worker) · `make web` (vite dev) · `LLM_MODE=mock` is the default.

## Current status
- [x] M0 scaffold (`/health`, Vite+React+Tailwind placeholder, `/api` proxy) and L1 engine + DB (26 tests). Next: L2.
- Engine entry points for L2: `path_builder.create_goal/submit_diagnostic`, `test_builder.start_attempt/strip_answers`,
  `branching.submit_attempt`, `pacing.goal_pacing`. SPEC §3 has clarifications (own-concept mastery, goal-cluster-only certs).
- Gotchas: `make` not installed on Windows -> `cd backend; ..\.venv\Scripts\python -m pytest -q`. Open gap: an attempt
  started before a branch can still be submitted after merge (consider "only newest attempt submittable" in L2).
