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

Debug tools: `scripts/llm_trace.py --goal N --failed [--full]` (prompts, responses, outcomes per provider request),
`scripts/llm_trace.py --stats [--goal N] [--days N]`, `scripts/role_packs.py --list|--delete`, `scripts/seed_demo.py [--behind]`, `scripts/test_all.py`.

## Next, in order

### 0. Now (user)
- Open + merge the PRs in order: `feature/full-m9a-why-usage`, `feature/full-m9b-intent`, `feature/full-daily-caps`,
  `feature/polish-1` (each built on the previous). Browser check M9b: on a roadmap type "I already know <topic>", "5 hours a week", "why am I
  on this detour?", "redo my plan" and some nonsense; each shows one proposal and acts only on the button.
- OpenRouter removed (user decision, key expired): live mode uses Groq + Gemini; Gemini verifies Groq's questions blind.
- Mistral is disabled (401 on every model; free API plan closed). Remove `MISTRAL_API_KEY` or re-enable with a paid key.
- Restart the API (migrates to `0012`; until then the usage page shows "No AI usage recorded yet" with the restart step first), build a roadmap live, open "AI usage" -> "Whole app": every model on its own
  with its HTTP outcomes, per provider, and all together. Same numbers in `scripts/llm_trace.py --stats`.

### 1. Next session: role-pack quality (backlog item 3)
Versions + refresh, `--promote`, minimum questions per topic, pre-warm a pack's questions after the first build.

### 2. Backlog (ordered by value; each is a small milestone or a PR)
1. ~~Per-provider daily caps~~ done (branch `feature/full-daily-caps`).
2. ~~Anti-gaming hard pool~~ done (branch `feature/m10a-hard-pool`).
3. **Role-pack quality:** versions + refresh, `--promote` into `app/data/`, minimum questions per topic, pre-warm a
   pack's questions after the first build.
4. **Old roadmaps** with `cluster_id = custom`: optional one-off backfill to their pack.
5. **Live smoke tests** per provider (`pytest -m live`, run by the user) and a weekly `check_providers.py`.
6. **One engine?** MERN on the roadmap engine (big, optional; user decision).

## Known limits (honest)
- Nothing since L3 is browser-verified by Claude; the user checks in the browser.
- Placeholder questions (mock) test what a topic covers, not the subject; real questions need one live run.
- Syllabi are not stored in packs (they are sized to each learner's daily time).
