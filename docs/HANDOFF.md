# Handoff (2026-12-12)

Read this, then `docs/NEXT.md` for the ordered plan. Rules and commands: `CLAUDE.md`. Decisions: `docs/DECISIONS.md`.

## State at a glance
- **Product:** complete through FULL_SPEC M9 plus M10a/M10b. Any goal (hand-written MERN track or AI-built roadmap)
  gets: topic graph, diagnostic / test out (hard questions after 3 skips in a row), daily lessons with sources, topic
  tests, AI-diagnosed refreshers that pause and merge back, pace monitor and re-plans, verifiable certificate, "Why?"
  drawer, "Ask AdaptiveAI" box, AI usage page. AI-designed roadmaps are saved as role packs and reused.
- **Accounts:** email + password, server-side sessions (HttpOnly cookie; Bearer for scripts/tests). Admins via
  `ADMIN_EMAILS`. No password reset yet.
- **Deploy:** one Docker image (API serves the built frontend), `docker compose up -d --build`, SQLite volume or
  optional Postgres. HTTPS proxy required in production (README "Deploy").
- **LLM:** mock by default. Live = Groq + Gemini (`backend/providers.yaml`). LLMs only propose; Python decides.
- **Database:** Alembic **`0013`**; the API migrates on start. Verified on SQLite and Postgres 16.
- **Tests:** 712 backend (713 on Postgres) + 133 frontend, data check and build green
  (`.venv\Scripts\python scripts\test_all.py`). Docker image built and run once by Claude (healthy, sign-up works).
- **Not browser-checked** by Claude since L3. Everything since M9a waits for the user's browser check.

## Branches: all pushed, no PRs open yet (each sits on the previous one; merge in this order)
| # | Branch | What |
|---|---|---|
| 1 | `feature/full-m9a-why-usage` | Lesson 500 fix (WAL, busy timeout, 503 + retry), "Why?" drawer, AI usage page, `llm_requests` (Alembic `0012`), `check_providers.py` |
| 2 | `feature/full-m9b-intent` | "Ask AdaptiveAI": one proposed action, done only after the learner confirms |
| 3 | `feature/full-daily-caps` | Free-tier daily limits per model (`llm/caps.py`) |
| 4 | `feature/polish-1` | Small UI polish, README notes |
| 5 | `feature/m10a-hard-pool` | `difficulty` on questions; hard-first diagnostic after 3 tested-out topics in a row |
| 6 | `feature/m10b-role-packs` | Pack topics served only with >= 6 covering questions; versions + `--refresh`; app-level pre-warm (`PACK_PREWARM_DAILY`); `--promote`; `--backfill` |
| 7 | `feature/auth` | Email + password, `sessions` (Alembic `0013`), sign-in throttle, admin-only whole-app usage, `scripts/claim_user.py` |
| 8 | `feature/production` | Dockerfile + compose, `/api` prefix + SPA serving, security headers/CSP, JSON 500, `/health` DB check, Postgres (`psycopg`), pinned requirements, Postgres-safe `0001`, this handoff |

To open the PRs: `gh auth login` first (the CLI is not signed in on this machine), then one PR per branch with the
previous branch as base (#1 into `main`). Known wart: commit `aa8987f` (branch 1) repeats the previous commit's message.

## Where things live (this round)
| Feature | Files |
|---|---|
| Hard pool | `engine/node_assessment.py` (`skip_streak`, `build_diagnostic(hard=)`), `node_flow.py` (`hard_next`, `hard_pool` decision), `data/node_banks/*.json` (`difficulty`) |
| Role-pack quality | `role_packs.py` (`ready_questions`, `refresh`, `promote`, `backfill`), `agents/orchestrator.py` (`prewarm_pack`), `scripts/role_packs.py` |
| Auth | `auth.py` (hashing, sessions, throttle, `current_user`), `auth_routes.py`, `models.User/AuthSession`, `migrations/versions/0013_auth.py`, `frontend/src/views/Onboarding.jsx`, `api.js` |
| Production | `main.py` (headers, `ApiPrefix`, SPA, errors, health, `startup_problems`), `config.py` (`APP_ENV`, `COOKIE_SECURE`, `ALLOWED_ORIGINS`, `SERVE_FRONTEND`, `ADMIN_EMAILS`), `Dockerfile`, `docker-compose.yml`, `.dockerignore` |

## Run and debug
- **Dev:** `make api` + `make web` (or the README's Windows commands). Restart the API after pulling a migration.
- **Verify:** `.venv\Scripts\python scripts\test_all.py`. Postgres: README "Deploy" -> "Test on Postgres".
- **Deploy:** README "Deploy" (`.env`: `APP_ENV=production`, `PUBLIC_BASE_URL`, `ADMIN_EMAILS`, keys).
- **Debug a live build:** `scripts/llm_trace.py --goal N --failed`; counts: `--stats`; providers: `check_providers.py`.
- **Accounts:** demo `scripts/seed_demo.py` -> `demo@example.com` / `demo-password` (dev only); old name-only
  accounts: `scripts/claim_user.py --name X --email Y`.
- **Role packs:** `scripts/role_packs.py --list | --refresh N | --promote N | --prewarm N | --backfill [--dry-run]`.

## Gotchas
- Never hold a database write across an LLM call: commit first.
- **One uvicorn worker only** (jobs and the sign-in throttle are in-process).
- Production cookies are `Secure`: without HTTPS in front, sign-in won't stick (localhost is fine).
- Tests sign in with `conftest.sign_in(client, name)` (Bearer header + `X-Test-User-Id`); cookies are cleared so
  several users can share one client. Never call `monkeypatch.undo()` in a test: it also undoes the conftest's temp
  `LEARNED_DIR`, pointing at the real `backend/learned`.
- New migrations must create parent tables first (Postgres checks foreign keys at CREATE). Register each in
  `db.REVISION_TABLES`.
- `.env` lives at the repo root, unquoted values, read at start; never commit it. PowerShell has no `git commit -F -`.
- Docker Desktop was left running and the `adaptiveai:latest` image kept.
