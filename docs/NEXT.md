# Where we are and what to build next

Read this first when asked "what do we build next" / "plan next" (short version + PR order: `docs/HANDOFF.md`). Then follow the process in CLAUDE.md (plan mode,
one milestone, tests, docs, summary). Specs: `docs/FULL_SPEC.md` (§13 milestones), decisions: `docs/DECISIONS.md`.

## The product (the user's vision)
One adaptive-learning product for any goal. Hand-written MERN is just one curriculum; for any other goal an agent
builds the same thing dynamically: a graph of topics, a diagnostic per topic (test out), lessons, gate tests,
AI-diagnosed remedial branches that pause the topic and merge back, pace monitoring and re-plans, and a verifiable
certificate. All in the same screens. What the AI designs is saved per role (role packs, same JSON formats as
`backend/app/data/`) and reused, so the next learner with that role gets it without regenerating.
Rules that never change: LLMs propose, Python validates and decides (pass/fail, unlocks, branches, merges,
certificates); every LLM feature has a mock/fallback; `AgentResult` + `agent_runs`; no learner name/id to providers;
no answer keys before submission.

## Done (merged unless noted)
| Milestone | What it gave us | Where |
|---|---|---|
| Lite L1-L5 | MERN tracks: diagnostic, path, module tests, branch/merge, certificate | `engine/`, `routers.py`, views |
| M1 (#4) | Per-goal graph tables, `GraphView`, Alembic | `engine/graph_store.py` |
| M2 (#5) | LLM router, task profiles, fixtures, `agent_runs` | `llm/router.py`, `llm_tasks.yaml` |
| M3 (#6) | Free-text goals -> validated curriculum | `agents/curriculum.py`, `engine/curriculum.py` |
| M4 (#7) | Background jobs + build progress | `jobs.py`, `agents/orchestrator.py` |
| M5 (#8) | Web grounding, evidence counts | `services/web.py`, `engine/skills.py` |
| M6 (#9) | Topic diagnostic/skip/partial/gate, question pools | `node_flow.py`, `agents/assessment.py` |
| M7 (#10) | Daily lessons with cited sources | `lesson_flow.py`, `agents/deepdive.py`, `agents/content.py` |
| M8a (#11) | Path Controller: refreshers, shared branches, prune, reopen | `branch_flow.py`, `engine/path_control.py` |
| M8b (#12) | Monitor (pace, struggle, coach note), re-plan | `agents/monitor.py`, `agents/replanner.py` |
| M8c (#13) | Live-build timeout fix, LLM trace, role packs, mock placeholder questions, roadmap certificates (Alembic `0011`), `/goals/{id}/path` for roadmaps, same screens for both goal kinds, `api.js` duplicate-key fix | `role_packs.py`, `roadmap_path.py`, `llm/trace.py`, `engine/placeholder_questions.py`, `frontend/src/lib/model.js` |
| Fix + M9a (branch `feature/full-m9a-why-usage`, PR pending) | Lesson 500 under a busy SQLite (WAL, 30s busy timeout, commit before LLM calls, 503 + retry), LLM call counter + `--stats`; "Why?" drawer (`GET /goals/{id}/decisions?node=`), AI usage page (`GET /usage`) | `why.py`, `engine/usage.py`, `usage_routes.py`, `llm/counter.py`, `ui/WhyDrawer.jsx`, `views/Usage.jsx` |
| Tracking + providers (same branch) | `llm_requests` (Alembic `0012`): one row per provider HTTP request with its HTTP status, MERN-track calls included; usage page by model / by provider / total, scope mine or whole app; `scripts/check_providers.py`; providers refreshed (Groq llama-3.1-8b removed, Gemini order by live answers, OpenRouter and Mistral disabled) | `llm/requests_log.py`, `engine/usage.py`, `scripts/check_providers.py`, `providers.yaml` |
| M9b (branch `feature/full-m9b-intent`, PR pending) | "Ask AdaptiveAI" box on a roadmap: typed request -> ONE action (open, test out, explain, weekly hours, re-plan) proposed by router task `intent_route` (live) or keywords (mock/fallback), validated by Python, carried out only after the learner confirms; stored as `decisions` kind `intent` (shown in the Why drawer); a requested re-plan skips the "behind N days" wait | `engine/intent.py`, `agents/intent.py`, `intent_routes.py`, `ui/IntentBox.jsx`, `lib/intent.js` |
| M10a (branch `feature/m10a-hard-pool`, on top of polish-1) | Anti-gaming hard pool: `difficulty` on questions (2 hard per topic in the banks, >= 5 asked of the LLM); after 3 diagnostics tested out in a row the next one draws hard questions first; `hard_pool` decision in the Why drawer; notices on the topic screen | `engine/node_assessment.py`, `node_flow.py`, `agents/assessment.py`, `views/Node.jsx` |
| Daily caps (branch `feature/full-daily-caps`, on top of M9b) | Free-tier daily limits: `daily_caps` per model in `providers.yaml` (Groq 1,000/day) counted from `llm_requests`, plus any 429 naming a daily quota (`http_429_day`); a reached model is skipped until its reset (`reset_utc_offset`: Groq UTC, Gemini Pacific); "Daily limits" card on the usage page, `--stats` lines | `llm/caps.py`, `llm/__init__.py`, `views/Usage.jsx` |
| M10b (branch `feature/m10b-role-packs`) | Role-pack quality: ready topics only (>= 6 covering questions), versions + `--refresh`, app-level pre-warm (`PACK_PREWARM_DAILY`), `--promote`, `--backfill` | `role_packs.py`, `agents/orchestrator.py`, `scripts/role_packs.py` |
| Auth (branch `feature/auth`) | Email + password, server sessions (Alembic `0013`), throttle, `ADMIN_EMAILS`, `claim_user.py` | `auth.py`, `auth_routes.py`, `views/Onboarding.jsx` |
| Production (branch `feature/production`) | Docker deploy, security headers, `/api` prefix + SPA, Postgres support, pinned deps | `main.py`, `Dockerfile`, `docker-compose.yml` |

Debug tools: `scripts/llm_trace.py --goal N --failed [--full]` (prompts, responses, outcomes per provider request),
`scripts/llm_trace.py --stats [--goal N] [--days N]`, `scripts/role_packs.py --list|--refresh|--promote|--prewarm|--backfill|--delete`, `scripts/claim_user.py`, `scripts/seed_demo.py [--behind]`, `scripts/test_all.py`.

## Next, in order

### 0. Now (user)
1. `gh auth login`, open the 8 stacked PRs and merge them in order (list + order: `docs/HANDOFF.md`).
2. Restart the API (migrates to `0013`). Old name-only accounts: `scripts/claim_user.py`.
3. Browser check: sign up / sign in / sign out; Why drawer, AI usage (admin vs. not), Ask box, daily limits; test out
   of 3 MERN topics -> the 4th diagnostic says "harder questions".
4. One live run (Groq + Gemini): build a roadmap for a new role, then `scripts/role_packs.py --list` shows its bank
   filling (pre-warm).
5. Optional: deploy (README "Deploy") behind HTTPS.

### 1. Next milestone: M11a account essentials (small; needs a user decision on email sending)
- Password reset by email: one-time token (sha256 stored, 30 min), `POST /auth/forgot` (same answer for unknown
  emails), `POST /auth/reset`; email via stdlib `smtplib` (`SMTP_HOST/PORT/USER/PASSWORD/FROM`; a Gmail app password
  works), printed to the log when SMTP is unset.
- Change password (signs out other sessions), delete account (goals, attempts, sessions; certificates stop verifying)
  and "download my data" (JSON).
- Decide first: which SMTP provider, and whether certificates survive account deletion.

### 2. Then (each a small milestone)
1. **M11b live smoke tests:** `pytest -m live` per provider (run by the user) + a weekly `check_providers.py`.
2. **M11c polish + demo:** empty/error states on the remaining pages, an accessibility pass (keyboard, contrast,
   focus), one demo seed covering M8-M11.
3. **M11d operations:** scheduled SQLite/Postgres backup in compose, structured JSON logs, a simple per-IP rate limit
   on expensive endpoints (goal creation, live builds).
4. **Optional (user decision):** Google sign-in (needs OAuth client + public URL); multi-worker scale (move jobs to a
   DB-polled worker process and the throttle to the DB); M12 "one engine" (MERN tracks on the roadmap engine).

## Known limits (honest)
- Nothing since L3 is browser-verified by Claude; the user checks in the browser.
- Placeholder questions (mock) test what a topic covers, not the subject; real questions need one live run.
- Syllabi are not stored in packs (they are sized to each learner's daily time).
