# Handoff (2026-12-11)

Read this, then `docs/NEXT.md` for the ordered plan. Rules and commands: `CLAUDE.md`. Decisions: `docs/DECISIONS.md`.

## State at a glance
- The product is complete through FULL_SPEC M9, plus free-tier daily limits. Any goal (hand-written MERN tracks or an
  AI-built roadmap) gets the same flow:
  - topic graph, diagnostic / test out, daily lessons with sources, topic tests
  - AI-diagnosed refreshers that pause and merge back
  - pace monitor and re-plans
  - verifiable certificate
  - "Why?" drawer
  - "Ask AdaptiveAI" box
  - AI usage page
- **LLM:** mock by default (`LLM_MODE=mock`, the fixtures). Live uses **Groq + Gemini** (OpenRouter and Mistral are
  disabled in `backend/providers.yaml`). LLMs only propose; Python validates and decides.
- **Database:** SQLite at Alembic **`0012`**; the API migrates on start.
- **Tests:** 682 backend + 132 frontend tests, data check and build green (`.venv\Scripts\python scripts\test_all.py`).
- **Browser checks:** done by the user. Since L3, nothing has been checked in a browser by Claude.

## Merge these PRs in order (each branch sits on the previous one)
| # | Branch | What |
|---|---|---|
| 1 | `feature/full-m9a-why-usage` | Lesson 500 fix (SQLite WAL, 30s busy timeout, commit before LLM calls, 503 + retry); LLM call counter; "Why?" drawer; AI usage page; per-model tracking (`llm_requests`, Alembic `0012`); `scripts/check_providers.py`; provider refresh; "No AI usage recorded yet" template |
| 2 | `feature/full-m9b-intent` | "Ask AdaptiveAI": a typed request -> ONE proposed action (open, test out, explain, weekly hours, re-plan); nothing happens until the learner confirms |
| 3 | `feature/full-daily-caps` | Free-tier daily limits: a model whose daily quota is used up is skipped until its reset; "Daily limits" card |
| 4 | `feature/polish-1` | Ask-box examples from the roadmap's own topics, friendly pace error, daily limits on the empty usage page, sticky first table column, focus back to "Why?" after closing, README + `.env.example` notes, this handoff |

Known wart: commit `aa8987f` (branch 1) repeats the message of the commit before it. Its code is correct.

## What was built in this round, and where
| Feature | Files |
|---|---|
| Lesson fix (database lock) | `backend/app/db.py`, `main.py` (503 on "locked"), `frontend/src/api.js` (GET retry) |
| Call counter (terminal line per request) | `backend/app/llm/counter.py` |
| "Why?" drawer | `backend/app/why.py`, `monitor_routes.py` (`GET /goals/{id}/decisions`), `frontend/src/ui/WhyDrawer.jsx` |
| AI usage page | `backend/app/engine/usage.py`, `usage_routes.py` (`GET /usage`), `frontend/src/views/Usage.jsx`, `lib/usage.js` |
| Per-request tracking | `backend/app/llm/requests_log.py`, `models.LlmRequest`, `migrations/versions/0012_llm_requests.py` |
| Provider check | `scripts/check_providers.py` |
| Intent router | `backend/app/engine/intent.py` (rules), `agents/intent.py`, `intent_routes.py`, `frontend/src/ui/IntentBox.jsx`, `lib/intent.js` |
| Daily limits | `backend/app/llm/caps.py`, `providers.yaml` (`daily_caps`, `reset_utc_offset`) |

## Run and debug
- **Start:** `make api` + `make web`, or the README's Windows commands. Restart the API after pulling a migration.
- **Verify:** `.venv\Scripts\python scripts\test_all.py` runs the tests, the data check and the build.
- **Debug a live build:** `scripts/llm_trace.py --goal N --failed`.
- **Counts:** `scripts/llm_trace.py --stats` shows per model and per task, plus the daily limits.
- **Providers:** `scripts/check_providers.py` shows which models exist and answer.
- **Demo data:** `scripts/seed_demo.py [--behind]`.

## Gotchas
- Never hold a database write (add/flush) across an LLM call: commit first (SQLite, one writer).
- `.env` lives at the repo root and is read at API start. Values are unquoted; never commit it.
- Daily limits:
  - Groq resets at UTC midnight. Gemini resets at Pacific midnight, and daylight saving is ignored, so it can come
    back up to an hour late.
  - Gemini's per-model numbers are only in AI Studio; copy them into `daily_caps` if wanted.
- Free models change often. When a model starts failing, run `check_providers.py` and edit `providers.yaml`.
- PowerShell has no `git commit -F -`: write the message to a file first.

## Branches after polish-1 (merge in order)
`feature/m10a-hard-pool` -> `feature/m10b-role-packs` -> `feature/auth` (email + password, Alembic `0013`) ->
`feature/production` (Docker, security headers, Postgres). README "Deploy" has the server steps.

## What's next (details in `docs/NEXT.md`)
1. **User:**
   - merge the 4 PRs
   - restart the API
   - browser check: Why drawer, AI usage, Ask box, daily limits
   - one live run with Groq + Gemini
2. **Fixes** from that check, if any.
3. ~~M10a, anti-gaming hard pool~~ done on `feature/m10a-hard-pool` (merge after `feature/polish-1`). Browser
   check: test out of 3 MERN topics; the 4th topic's diagnostic card says it uses harder questions.
4. ~~M10b, role-pack quality~~ done on `feature/m10b-role-packs` (`scripts/role_packs.py --help`).
5. **M10c, live smoke tests:** `pytest -m live`, run by the user, plus a weekly provider check.
6. **M10d, polish + demo:** empty and error states on the other pages, an accessibility pass, a demo seed for M8–M10.
7. **Optional, the user's decision:** M11 "one engine", with the MERN tracks on the roadmap engine.
