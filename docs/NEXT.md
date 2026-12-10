# Where we are and what to build next

Read this first when asked "what do we build next" / "plan next". Then follow the process in CLAUDE.md (plan mode,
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
| Tracking + providers (same branch) | `llm_requests` (Alembic `0012`): one row per provider HTTP request with its HTTP status, MERN-track calls included; usage page by model / by provider / total, scope mine or whole app; `scripts/check_providers.py`; providers refreshed (Groq llama-3.1-8b removed, Gemini order by live answers, OpenRouter free IDs updated, Mistral disabled) | `llm/requests_log.py`, `engine/usage.py`, `scripts/check_providers.py`, `providers.yaml` |

Debug tools: `scripts/llm_trace.py --goal N --failed [--full]` (prompts, responses, outcomes per provider request),
`scripts/llm_trace.py --stats [--goal N] [--days N]`, `scripts/role_packs.py --list|--delete`, `scripts/seed_demo.py [--behind]`, `scripts/test_all.py`.

## Next, in order

### 0. Now (user)
- Open the PR for `feature/full-m9a-why-usage` (lesson fix + M9a + per-model tracking + provider refresh).
- **OpenRouter key expired (401)**: create a new key at openrouter.ai and put it in `.env` (`OPENROUTER_API_KEY`);
  then `.venv\Scripts\python scripts\check_providers.py --provider openrouter` should show 200s.
- Mistral is disabled (401 on every model; free API plan closed). Remove `MISTRAL_API_KEY` or re-enable with a paid key.
- Restart the API (migrates to `0012`; until then the usage page shows "No AI usage recorded yet" with the restart step first), build a roadmap live, open "AI usage" -> "Whole app": every model on its own
  with its HTTP outcomes, per provider, and all together. Same numbers in `scripts/llm_trace.py --stats`.

### 1. M9b: intent router (next session)
A free-text box on the dashboard ("I only have 5 hours a week now", "skip SQL, I know it", "why am I on this
detour?") -> router task `intent_route` (FULL_SPEC llm_tasks: groq fast, temperature 0, 8s) proposes ONE action
from a fixed enum; mock = keyword heuristic. Python resolves the topic by title/key and validates it; the reply is a
proposal the learner confirms. Planned actions (each reuses existing logic, none grades or unlocks):
- `open(topic)` / `test_out(topic)` -> open the topic screen (test-out only if its diagnostic is still allowed)
- `explain(topic?)` -> open the "Why?" drawer (M9a)
- `set_weekly_hours(n)` -> new small `PATCH /goals/{id}` (pace + future syllabi use it), confirmed first
- `replan` -> ask the re-planner for an offer now (reuse `replanner.offer`), shown as the usual re-plan card
- `unknown` -> "Try: ..." examples
Decision row `kind=intent` for the drawer; `agent_runs` as always.

### 2. Backlog (ordered by value; each is a small milestone or a PR)
1. **Per-provider daily caps** from `llm_requests` (free-tier RPD: e.g. Gemini Flash ~20-500/day, Groq gpt-oss
   1,000/day): skip a model that hit its cap today instead of burning requests on 429s; show "cap reached" on the
   usage page.
2. **Anti-gaming hard pool** (FULL_SPEC section 3): after 3 tested-out topics in a row, the next diagnostic draws hard
   questions only (needs `difficulty` on pool questions).
3. **Role-pack quality:** versions + refresh, `--promote` into `app/data/`, minimum questions per topic, pre-warm a
   pack's questions after the first build.
4. **Old roadmaps** with `cluster_id = custom`: optional one-off backfill to their pack.
5. **Live smoke tests** per provider (`pytest -m live`, run by the user) and a weekly `check_providers.py`.
6. **One engine?** MERN on the roadmap engine (big, optional; user decision).

## Known limits (honest)
- Nothing since L3 is browser-verified by Claude; the user checks in the browser.
- Placeholder questions (mock) test what a topic covers, not the subject; real questions need one live run.
- Syllabi are not stored in packs (they are sized to each learner's daily time).
