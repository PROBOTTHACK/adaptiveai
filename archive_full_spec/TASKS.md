# Milestones (do in order; one per Claude Code session)

- [ ] **M0 Scaffold** — repo layout, FastAPI + Vite/React/Tailwind skeleton, `.env.example`, health endpoint, pytest runs, git init.
- [ ] **M1 Graph + engine core** — `webdev_graph.json`, `graph.py`, `grader.py`, `path_builder.py` with unit tests (no LLM, no API yet).
- [ ] **M2 LLM router** — per docs/LLM_PROVIDERS.md: adapters, providers.yaml, tier-major fallback, rate limiter + pauses, cooldowns,
      validators, call log, mock mode, fixtures for all prompts, thorough tests with fake adapters (no network).
- [ ] **M3 DB + auth** — models, Alembic, register/login (JWT), frontend auth pages.
- [ ] **M4 Goal -> diagnostic -> path** — endpoints + UI: goal prompt, clarifying Qs, diagnostic, path creation (skips high-confidence concepts).
- [ ] **M5 Modules + tests** — module generation/caching, YouTube service, ModuleView, test start/submit, ResultView, advance logic,
      plus `scripts/prewarm_content.py` (pre-generates & caches modules + question banks for the whole web-dev graph).
- [ ] **M6 Branch/merge** — `branching.py` state machine with thorough unit tests, API integration, PathView branch lanes, merge-back. (THE core feature)
- [ ] **M7 Dashboard + pacing + certificates** — dashboard, pacing, cert PDF, verify page.
- [ ] **M8 Polish + demo** — error states, loading states, seed demo user, README, demo script, Docker Compose, record demo video.

Definition of done for each: tests pass, works in `LLM_MODE=mock`, committed, CLAUDE.md "Current status" updated.
