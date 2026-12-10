# AdaptiveAI — read this first (keep it short)

Adaptive learning MVP: learner picks a goal (a cluster, e.g. "React Mastery") + deadline -> 1 question/concept diagnostic ->
path of modules -> each module ends with a 5-question test. Pass = next module. Fail on a prerequisite concept ->
a remediation BRANCH is spawned; finishing it MERGES back to the paused module. Mastering a cluster -> verifiable certificate.

**Start here for "what's next": `docs/NEXT.md`** (what is done, where it lives, the ordered plan).
Full spec: `docs/SPEC.md` (read once per session, only the parts you need). Milestones: `docs/TASKS.md`.
`archive_full_spec/` is the old big spec. DO NOT read it unless I ask.

## Scope (do not exceed; if something seems to need more, ask)
IN: name-only login, goal+deadline, diagnostic, path, modules, tests, branch/merge, pacing, certificate (PDF + verify), simple UI.
OUT: JWT/passwords, Docker, Postgres, Redis, vector DB, rate-limit engine, provider key rotation, YouTube API,
clarifying questions, gamification, proctoring, more subjects.

## Stack
FastAPI + SQLAlchemy (SQLite; Alembic migrations in `backend/migrations/`, tests use `create_all`) in `backend/`; React + Vite + Tailwind in `frontend/`; reportlab for PDF; httpx for LLM.

## Rules
1. Grading and state transitions (pass/fail/branch/merge) are plain deterministic Python in `backend/app/engine/`; the
   engine never calls an LLM. In live mode the LLM may only PROPOSE (`planner.py`: path order, refresher concepts);
   the engine validates every proposal and falls back to its fixed rules (SPEC 7a).
2. The hand-written `question_bank.json` is the only question source in mock mode and the live fallback. Live mode adds
   LLM question pools per concept + level (`questions.py`, validated, cached) and lessons (`llm.py`, cached per concept).
   Mock mode = template lesson, standard path, bank questions; tests always run mock (real provider keys removed).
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
`make test` (backend + frontend unit tests) · `make check` · `make verify` (= `scripts/test_all.py`: tests + data check + build)
· `make api` (uvicorn, 1 worker) · `make web` (vite dev) · `LLM_MODE=mock` is the default.
Windows without Make: `.venv\Scripts\python scripts\test_all.py` (see README for the rest).

## Current status
- [x] M0 scaffold, L1 engine + DB, L2 API (`routers.py`, routes at root; Vite proxy strips `/api`) + `llm.py` + cert PDF
  + `scripts/seed_demo.py`.
- [x] L3 frontend ("Ink & Signal" design; views in `frontend/src/views/`, shared UI in `ui/`, logic + node tests in `lib/`).
  Automated: 42 backend tests, 30 frontend tests (`npm test`), `npm run build`, `check_data.py` green. Browser flows were
  verified manually by the user (not by Claude). Next: L4 (see `docs/TASKS.md`).
- [x] L4: README, docs reconciled, LLM budget/cleanup, slow-lesson UI, assessment draft, `PUBLIC_BASE_URL`,
  `scripts/test_all.py`, `test_acceptance.py` (A-E). Automated: 71 backend + 47 frontend tests, build, data check green.
  Not yet browser-verified: the L4 UI changes (see TASKS). Optional left: `prewarm.py`, one live-provider check.
- [ ] L5 (branch `feature/l5-personalized-learning`, not committed yet): MERN catalog (16 concepts, 6 clusters), LLM path +
  refresher proposals, question pools, profile on goals. Automated: 96 backend + 60 frontend tests, build, data check green.
  Not browser-verified; no live call made. Old SQLite DBs must be recreated (new columns).
- Full (`docs/FULL_SPEC.md`, one milestone per session, decisions in `docs/DECISIONS.md`):
  - [x] M1 (merged, PR #4): per-goal graph tables + `GraphView` (`engine/graph_store.py`),
    `mern` role template (`role_templates.py`), Alembic `0001` Lite baseline + `0002` graph; API migrates on start.
  - [x] M2 (merged, PR #5): `app/llm/` package (`complete_json` low-level,
    `router.generate(task, messages, schema) -> AgentResult` in `app/agents/`), task profiles `backend/llm_tasks.yaml`,
    `agent_runs` (Alembic `0003`, rows via `router.log_to(db)`), fixtures `tests/fixtures/llm/<task>.json` + `bad/`.
    `migrate()` stamps unversioned DBs by the tables present (`db.REVISION_TABLES`: register each new revision).
    Automated: 171 backend + 87 frontend tests, data check, build green; dev DB copy upgraded to `0003`.
    Live smoke test is opt-in (`pytest -m live`), not run by Claude.
  - [x] M3 (merged, PR #6): free-text roadmap goals (`goals.kind` track|roadmap,
    Alembic `0004`), `engine/curriculum.py` (`validate_curriculum`, heuristic goal parse), `agents/curriculum.py`
    (router tasks `goal_parse`, `skill_synthesis`), 4 role templates `data/role_templates/*.json`,
    `GET /goals/{id}/curriculum`, frontend `views/Roadmap.jsx` + "Describe your goal" tab, `lib/roadmap.js`.
    Roadmap goals are read-only until M6 (409 on diagnostic/path). Automated: 287 backend + 92 frontend tests, data
    check (incl. templates), build green. Not browser-verified; no live call.
  - [x] M4 (merged, PR #7): `jobs` table (Alembic `0005`), `app/jobs.py`,
    `agents/orchestrator.py` (`run_job`, `build_curriculum`), roadmap builds in the background (`POST /goals` -> `{goal, job}`,
    `GET /jobs/{id}`, `POST /goals/{id}/curriculum/rebuild`), restart recovery, `GOAL_DAILY_LLM_CALLS` ceiling in
    the router, frontend build screen (`lib/jobs.js` polling). Not browser-verified; no live call.
  - [x] M5 (merged, PR #8): `services/web.py` (Tavily, `SEARCH_API_KEY`; sample
    sources in `data/web_samples/` otherwise), `engine/skills.py` + `data/skill_aliases.json` (evidence counted by
    Python), Alembic `0006` (`web_cache`, `curricula.sources/evidence_kind`), 5 build stages, evidence + sources in the
    roadmap UI. Automated: 330 backend + 99 frontend tests, data check, build green. Not browser-verified; no live
    search or LLM call.
  - [x] M6 (merged, PR #9): roadmap topics playable. `engine/node_assessment.py`
    (pure rules), `agents/assessment.py` (lint, `node_questions` + blind `node_verify`, pools), `node_flow.py` +
    `node_routes.py` (`/nodes/{id}/...`), job `build_questions`, banks `data/node_banks/` (MERN, AI Engineer),
    Alembic `0007`, frontend `views/Node.jsx` + `lib/nodes.js`. Automated: 416 backend + 103 frontend tests, data
    check, build green. Not browser-verified; no live call.
  - [x] M7 (merged, PR #10): daily lessons per topic. `engine/syllabus.py` (rules, gate at
    80%), `agents/deepdive.py` (`node_syllabus`), `agents/content.py` (`lesson_compose`, Tavily sources, grounded
    flag), `lesson_flow.py`, jobs `build_syllabus`/`build_lesson`, Alembic `0008`, frontend `views/NodeLesson.jsx` +
    `lib/lessons.js`. Automated: 491 backend + 107 frontend tests, data check, build green. Not browser-verified; no
    live call.
  - [x] M8a (merged, PR #11): Path Controller. `engine/path_control.py` (gaps,
    decision table, root-cause validation), `agents/path_controller.py` (`root_cause`), `branch_flow.py` (shared
    refreshers, pause/merge, prune, reopen), `branch_routes.py` (`/remedial/{id}/...`), Alembic `0009`
    (`remedial_items`, `remedial_links`, `decisions`), frontend `views/Remedial.jsx` + `lib/branches.js`. Automated:
    541 backend + 110 frontend tests, data check, build green. Not browser-verified; no live call.
  - [x] M8b (merged, PR #12): Learner Monitor + re-plan. `engine/monitor.py`
    (formulas), `engine/replan.py`, `agents/monitor.py` (`coach_note`), `agents/replanner.py` (`replan_order`,
    accept carries progress by key), `monitor_routes.py`, Alembic `0010` (`learner_signals`), Monitor panel +
    re-plan card in `Roadmap.jsx`, `lib/monitor.js`, `seed_demo.py --behind`. Automated: 594 backend + 113
    frontend tests, data check, build green. Not browser-verified; no live call.
  - [x] Fix + M8c (branch `feature/full-m8c-unified`, PR pending): live-build timeouts, LLM trace
    (`llm/trace.py`, `scripts/llm_trace.py`), role packs (`role_packs.py`, `backend/learned/`, `scripts/role_packs.py`),
    mock placeholder questions, roadmap certificates (Alembic `0011`), `GET /goals/{id}/path` for roadmaps
    (`roadmap_path.py`), same screens for both goal kinds (`lib/model.js`), `api.js` duplicate-key fix. Automated:
    616 backend + 117 frontend tests, data check, build green. Browser check found a lesson 500 (SQLite lock), fixed
    with LLM call counting (`llm/counter.py`, `llm_trace.py --stats`): 624 backend + 118 frontend tests green. Next:
    re-check lessons live, then M9 (`docs/NEXT.md`).
  - [x] M9a (branch `feature/full-m9a-why-usage`, PR pending; carries the lesson fix): "Why?" drawer (`why.py`,
    `GET /goals/{id}/decisions?node=`, `ui/WhyDrawer.jsx` on topic, refresher, paused topics, re-plan card) and AI usage
    page (`engine/usage.py`, `GET /usage`, `views/Usage.jsx`, shared with `llm_trace.py --stats`). Read-only, no new
    table. Same branch: per-model tracking `llm_requests` (Alembic `0012`, `llm/requests_log.py`, every provider HTTP
    request with its status), usage page by model/provider/total, `scripts/check_providers.py`, providers refreshed
    (Mistral and OpenRouter disabled: live = Groq + Gemini; Gemini is the blind verifier); `/usage` answers `recording: false` instead of a 500 on an unmigrated
    DB and the page shows a "No AI usage recorded yet" template. Automated: 640 backend + 125 frontend tests, data check, build green.
    Not browser-verified.
  - [x] M9b (branch `feature/full-m9b-intent`, on top of M9a; PR pending): intent router. "Ask AdaptiveAI" box
    (`ui/IntentBox.jsx`) on roadmaps -> `POST /goals/{id}/intent` proposes ONE action (`engine/intent.py` rules,
    `agents/intent.py`, router task `intent_route`; mock = keywords), `.../intent/{decision}/confirm` carries it out
    (open / test-out / Why drawer / weekly hours / forced re-plan). Decisions kind `intent`. No new table.
    Automated: 673 backend + 129 frontend tests, data check, build green. Not browser-verified.
  - [x] Daily caps (branch `feature/full-daily-caps`, on top of M9b; PR pending): `llm/caps.py` skips a model whose
    free daily quota is used up (`daily_caps` in `providers.yaml`, or a 429 naming a daily quota) until its reset;
    "Daily limits" card on the usage page. Automated: 681 backend + 131 frontend tests, data check, build green.
    Not browser-verified. Next: anti-gaming hard pool (`docs/NEXT.md`).
- Gotchas: `make` not installed on Windows -> `.venv\Scripts\python scripts\test_all.py`. Only the newest attempt
  is submittable (409 otherwise). SPEC §7 notes: 100-350-word summary tolerance, only LLM lessons cached, live calls are synchronous
  (90s budget). Debug a live build with `scripts/llm_trace.py --goal N --failed`. `.env` lives at the repo root, values unquoted, read at API start. `DATABASE_URL` is relative to the API's cwd
  (`backend/`). PowerShell has no `git commit -F -`: write the message to a file.
  SQLite runs in WAL with a 30s busy timeout: never hold a write (flush/add) across an LLM call, commit first.
  Count of LLM calls: `scripts/llm_trace.py --stats`. Restart the API after pulling a new migration.
  Free-tier daily limits: `daily_caps` / `reset_utc_offset` in `providers.yaml` (`llm/caps.py`). Browser checks are done by the user, not Claude.
