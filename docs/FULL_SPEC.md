# AdaptiveAI Full — Multi-Agent Spec

Drop this at `docs/FULL_SPEC.md`. It extends `docs/SPEC.md` (Lite). Where the two conflict, this file wins for everything
under `backend/app/agents/` and the new tables. The Lite rules that stay: **LLM proposes, Python validates, LLM never
grades, everything has a mock/fallback path.**

---

## 0. What changes from Lite (read this first)

| | Lite | Full |
|---|---|---|
| Goal | Pick one of 6 fixed MERN clusters | Free-text: "I want to be an AI Engineer in 3 months" |
| Concept graph | Static `webdev_graph.json` | **Generated per goal**, stored in DB |
| Diagnostic | One test up front, 1 Q per concept | **No up-front test.** Curriculum is built first; **each main node has its own diagnostic** |
| Skip logic | Concepts answered right in diagnostic are dropped | Pass node diagnostic → node skipped. Fail → node opens → learn → gate test unlocks next |
| LLM use | Lesson text, path proposal, review pick | 7 agents, task-specific model routing across 4 providers |
| Content | LLM-written lesson | Grounded in fetched web sources, formatted, with citations |
| Branching | Fixed rule: failed prereq → branch | Heuristic detects, AI diagnoses root cause, Python validates |
| Latency | Synchronous (up to 90s) | **Background jobs + progress polling/SSE** |

The single biggest architectural change: `engine/graph.py` stops reading a JSON file and reads a per-goal graph from the
DB. Everything else (grader, state machine, pacing, certificates) is reused, not rewritten.

---

## 1. Core principle: heuristics first, AI where judgment is needed

For every decision, Python computes a **heuristic default**. The AI may **override within bounds** or add a rationale.
If the AI fails, times out, or returns something invalid, the heuristic result is used. Every decision row stores
`source: "heuristic" | "<provider>/<model>"` and a `rationale` so the UI can show "why".

| Decision | Heuristic (always computed) | AI adds |
|---|---|---|
| Which skills the goal needs | Frequency count over fetched job postings / roadmaps | Synthesis, dedupe, naming, ordering rationale |
| Node order | Topological sort on prereq edges | Tie-breaking by learner background |
| Weekly/daily split | `hours_per_node` × weekly hours vs deadline | Rebalancing, project placement |
| Skip a node | Diagnostic ≥ 0.75 and no subtopic < 0.4 | Nothing. Never AI. |
| Partial skip | Open only subtopics scoring < 0.6 | Explain which parts opened |
| Open a remedial branch | Weak prereq / weak subtopic < 0.5 | Root-cause: which *micro-concept* is missing |
| Merge a branch | Branch gate test passed | Nothing. Never AI. |
| "Is learner struggling?" | Struggle score formula (§6.6) | Plain-language coaching note |
| Re-plan when behind | Drop optional nodes, compress review | Propose which to drop, validated |

**AI never decides:** pass/fail, mastery, unlocking, certificate issuance.

---

## 2. Agents

Seven agents. Each is a Python module in `backend/app/agents/` with a pydantic input model, a pydantic output model, a
`run()` that returns `AgentResult(data, source, rationale)`, and a deterministic fallback.

### 2.1 Orchestrator (`agents/orchestrator.py`)
**Not an LLM.** A deterministic workflow engine. LLM-based orchestrators are the #1 source of flaky multi-agent apps;
you want a state machine that is testable.

- Owns the goal lifecycle (§3) and the job queue.
- Subscribes to events (`goal.created`, `curriculum.ready`, `node.unlocked`, `test.submitted`, `lesson.completed`,
  `learner.behind`) and dispatches the right agent(s).
- Enforces budgets: max LLM calls per goal build, per-provider rate limits, retries, timeouts.
- Writes every agent invocation to `agent_runs` (agent, provider, model, tokens, latency, ok, fallback_used).
- Optional (M8): a tiny LLM **intent router** only for free-text user chat ("make this harder", "skip ahead", "I only
  have 5 hours/week now"). It maps text → one of a fixed set of commands; Python executes the command.

### 2.2 Curriculum Architect (`agents/curriculum.py`)
**Runs once per goal, and again on re-plan.**

Input: goal text, deadline, weekly hours, profile (level, background, aim).
Steps:
1. **Goal parser** (LLM, small): extract `{role, domain, horizon_weeks, level, constraints}`. Ask ≤2 clarifying questions
   only if role is ambiguous. Heuristic fallback: regex for duration + keyword match for role.
2. **Market research** (tool, no LLM): `services/web.py` searches 6–10 job postings/roadmaps for the role, fetches
   them, extracts skill mentions.
3. **Skill synthesis** (LLM, long context): cluster skills, name them, mark `must_have` vs `nice_to_have` by frequency,
   propose prerequisite edges and `est_hours` per node.
4. **Validate & schedule** (Python): see §5. Output is a DAG of **main nodes**, grouped into weeks.

Output (`CurriculumPlan`):
```json
{
  "role": "AI Engineer",
  "horizon_weeks": 12,
  "nodes": [
    {"key": "python_core", "title": "Python for ML", "summary": "...", "prereqs": [],
     "est_hours": 14, "priority": "must_have", "week_start": 1, "week_end": 2,
     "subtopics": ["data structures", "OOP", "numpy basics"],
     "evidence": {"mentioned_in": 8, "of": 10, "sources": ["url1", "url2"]}}
  ],
  "rationale": "..."
}
```
Fallback if everything fails: a template curriculum for known roles (`data/role_templates/*.json`; ship 3–4: AI/ML
Engineer, Full-stack, Data Analyst, Backend). This keeps mock mode useful.

### 2.3 Topic Deep-Dive Agent (`agents/deepdive.py`)
**Runs per node, lazily** (when the node becomes `available`, and prefetched for the *next* node).

Breaks one main node into **daily lessons**: ordered subtopics with `day_index`, objectives, estimated minutes, a
practice task, and (every ~5 lessons) a mini-project. Subtopic list from the Architect is the seed; this agent
expands/reorders and sizes them to the learner's daily time.

Output (`NodeSyllabus`): `lessons[]` with `{key, title, objectives[3], est_minutes, kind: lesson|practice|project|review, search_queries[2]}`.
`search_queries` are what the Content Agent will use, so grounding stays consistent.

### 2.4 Content Agent (`agents/content.py`)
**Runs per lesson, lazily, cached.** Two phases so web grounding and formatting are separable and testable:

1. **Gather** (tool): `services/web.py` → search → pick top 3–5 sources → fetch → extract main text (trafilatura or
   readability) → truncate to a token budget. YouTube search via `services/youtube.py` for 2–3 videos.
2. **Compose** (LLM): write the lesson **from the extracted material**, not from memory, into the fixed `Lesson` shape
   (summary, key_points, snippets, practice, plus `sources[]` with title+url+what-it-contributed).

Rules:
- Paraphrase; never paste source text. Store extracted text only transiently, keep `sources[]` (url, title) and the
  composed lesson. Link out for the full material.
- Code snippets must be marked `unverified` unless run (optional M7: execute Python snippets in a sandbox).
- Every lesson shows its sources. If gather fails → compose from model knowledge and mark `grounded: false`.
- Cache key: `(lesson_key, level)`. A `version` column lets you regenerate.

### 2.5 Assessment Agent (`agents/assessment.py`)
**Builds all questions.** Two products:

- **Node diagnostic** (`kind="diagnostic"`): 6–8 MCQs covering *all* subtopics of the node, tagged by subtopic, mixed
  difficulty. Used to decide skip / partial skip / open.
- **Gate test** (`kind="gate"`): 5 questions after the node is learned, plus 1 spaced-review question from an earlier
  node (retention check). Pass → unlock next.
- **Branch test** (`kind="branch"`): 3–4 questions on the remedial concept only.

Quality pipeline (this is where the 4 providers earn their keep):
1. **Generate** with provider A.
2. **Verify** with provider B: B answers the question blind. If B's answer ≠ `correct_index`, discard the question.
3. **Python lint**: 4 distinct options, valid index, no "all of the above", length bounds, no duplicate stems.
4. Store in `question_pools(node_key, subtopic_key, level)`; tests draw from pool, never wait on the LLM (same as Lite).
5. If pool is empty at test time → hand-written fallback bank for known templates, else generate synchronously with a
   short budget and show "Preparing your test…".

Question types for v1: MCQ only. v2: short-answer with LLM rubric grading is **allowed only as advisory** (never
counts toward pass/fail unless the learner opts in); code-output prediction questions are deterministic and fine.

### 2.6 Learner Monitor (`agents/monitor.py`)
**Mostly heuristic.** Runs after every lesson completion and test submit.

Computes per node and per goal (§6.6): pace status, struggle score, engagement, retention risk. Emits events:
`learner.behind`, `learner.struggling(node)`, `learner.ahead`, `learner.idle(days)`.

LLM role (optional, cheap model): turn the numbers into a 2–3 sentence coaching note and a suggested action. The
suggested action must be one of a fixed enum (`add_review_day`, `slow_down`, `compress`, `drop_optional`, `none`);
Python decides whether to apply it.

### 2.7 Path Controller (`agents/path_controller.py`)
**Decides which paths open, which branches merge, which gaps get remedial branches.** Heuristics + AI, as requested.
Details in §6.

---

## 3. Goal lifecycle

```
goal.created
  └─> [Architect] parse goal → research → synthesize → validate        (job, 20-60s, progress events)
curriculum.ready  (all nodes status=locked except via diagnostic gating; NO test yet)
  └─> user sees full roadmap (weeks → nodes) immediately
node N becomes "pending_diagnostic"  (first node, plus any node whose prereqs are passed/skipped)
  └─> user clicks node → [Assessment] node diagnostic
        ├─ PASS (≥0.75, no subtopic <0.4)  → node = skipped(mastered), unlock dependents
        ├─ PARTIAL (≥0.5 but weak subtopics) → node opens with ONLY weak subtopics as lessons
        └─ FAIL → node opens fully
node open
  └─> [DeepDive] syllabus → [Content] lessons (lazy, prefetch next)
  └─> learner completes lessons (mini-check optional per lesson)
  └─> gate test unlocks when ≥80% of lessons are completed
gate test submitted
  ├─ PASS → node passed → dependents become pending_diagnostic; [Monitor] update
  └─ FAIL → [Path Controller] → remedial branch OR retry (see §6)
branch resolved → merge back → parent retries gate test (new questions emphasizing weak subtopics)
all must_have nodes passed/skipped → goal completed → certificate
```

Note on a failed diagnostic: the user asked "if you failed it will open and you have to learn it and give the test to
unlock next topic". That is exactly: diagnostic fail → learn → gate test → unlock. A diagnostic *pass* skips both
learning and the gate test.

Anti-gaming: if a learner skips ≥3 nodes in a row by diagnostic, the next diagnostic draws from the *hard* pool only,
and skipped nodes get one spaced-review question later (retention check). If that review fails, the node reopens as a
review lesson (not a full node).

---

## 4. Data model changes

New or changed tables (SQLAlchemy). Lite tables `users`, `goals`, `certificates`, `test_attempts` stay; `goals` gains
`goal_text`, `parsed` (JSON), `curriculum_status`, `horizon_weeks`.

```
curricula        id, goal_id, version, role, rationale, source, created_at, active
nodes            id, curriculum_id, key, title, summary, est_hours, priority, week_start, week_end,
                 evidence(JSON), position
node_edges       node_id, prereq_node_id
subtopics        id, node_id, key, title, position
path_items       (Lite table) + node_id, subtopic_id nullable, kind: main|branch|review, status adds:
                 pending_diagnostic | skipped
lessons          id, node_id, key, day_index, kind, est_minutes, syllabus(JSON)
lesson_content   lesson_id, level, content(JSON), sources(JSON), grounded(bool), served_by, version
lesson_progress  goal_id, lesson_id, status, started_at, completed_at, minutes_spent
question_pools   node_key, subtopic_key, level, questions(JSON), generated_by, verified_by
mastery          (Lite) keyed by (goal_id, node_id, subtopic_id) instead of concept_id
decisions        id, goal_id, agent, kind, input_digest, output(JSON), source, rationale, accepted(bool), created_at
agent_runs       id, goal_id, agent, provider, model, task, tokens_in, tokens_out, latency_ms, ok, fallback_used, error
jobs             id, goal_id, type, payload(JSON), status, attempts, progress(JSON), error, created_at, finished_at
learner_signals  id, goal_id, node_id nullable, kind, value(JSON), created_at
web_cache        url_hash, url, fetched_at, title, text_digest, extracted_text(TEXT, short TTL)
```

Migrations: you still have none. Add **Alembic now**, because this schema will change a lot. Lite's "delete the SQLite
file" approach will hurt once you have real progress data.

`graph.py` becomes `GraphView(goal_id)` with the same method names (`prereqs`, `ancestors`, `topo_order`,
`cluster_concepts` → `node_subtopics`) reading from `nodes/node_edges`. Keep the old static graph as one of the
`role_templates` so Lite tests keep passing.

---

## 5. Curriculum validation (Python, non-negotiable)

Every `CurriculumPlan` from the AI passes through `validate_curriculum()`:

1. Node keys unique, slugified; 6 ≤ nodes ≤ 24 (scale with `horizon_weeks`).
2. Edges reference existing nodes; **DAG check** (reject cycles → drop the weakest edge by evidence, re-check).
3. `must_have` nodes cannot be removed by later AI steps; AI can only reorder/merge `nice_to_have`.
4. Time budget: `Σ est_hours(must_have) ≤ 0.85 × (horizon_weeks × weekly_hours)`. If violated: scale `est_hours` down
   to a floor of 60%, then demote lowest-evidence nodes to `nice_to_have`, then drop them, and record the reason in
   `rationale`. **Tell the user honestly** if the goal is unrealistic in the time ("AI Engineer in 3 months at 5
   h/week isn't realistic. Here's the part that fits, ending at X").
5. Week assignment: greedy fill by topological order, ≤ weekly_hours per week, projects placed at week boundaries.
6. At least one project node in the last 25% of the schedule for job-ready goals.
7. Titles ≤ 80 chars, summaries ≤ 300 chars, no URLs inside titles.

---

## 6. Path Controller: heuristics + AI

### 6.1 Inputs
Test result (`concept/subtopic scores`, wrong questions with their subtopic tags), mastery table, graph edges, attempt
history for this node, lesson progress, Monitor signals.

### 6.2 Step 1 — Heuristic gap detection (always)
```
weak_subtopics  = subtopics in this node with score < 0.5
weak_prereqs    = direct prereq nodes (or their subtopics) with score < 0.5 AND not passed/skipped
repeat_failure  = attempts_on_node >= 2 with the same weak subtopic both times
```

### 6.3 Step 2 — Choose action (heuristic decision table)
| Condition | Action |
|---|---|
| `weak_prereqs` non-empty and depth < 2 | `branch(prereq)` |
| `weak_subtopics` non-empty, no weak prereqs, first failure | `retry_with_focus` (re-open only those lessons, new test) |
| `weak_subtopics` and `repeat_failure` | `branch(micro_remedial)` ← AI helps here |
| score in [0.6, 0.7) and nothing weak | `retry` (near miss; no branch) |
| depth ≥ MAX_DEPTH | `retry` + flag to Monitor (struggling) |

### 6.4 Step 3 — AI root-cause diagnosis (only when action is a branch or `repeat_failure`)
Prompt includes: node title, subtopic list, wrong question stems (≤5), scores, learner profile, the list of *candidate*
concepts (existing prereq nodes/subtopics) and permission to propose up to **2 new micro-concepts** if no candidate
explains the errors. Output:
```json
{"root_causes": [{"ref": "node:js_async", "why": "..."}, {"ref": "new:event_loop_basics", "title": "Event loop basics", "why": "..."}],
 "branch_order": ["new:event_loop_basics", "node:js_async"], "learner_note": "..."}
```
**Validation:** `ref` must be a candidate or a `new:` item; ≤3 items total; `new:` items need a title ≤ 60 chars; the
Content/DeepDive agents then generate a mini-lesson for them. Anything invalid → heuristic branch list.

### 6.5 Branch lifecycle (reuses Lite state machine)
- `create_branch`: pause parent item, create branch items (kind `branch`), first available. Parent stays `paused`.
- Each branch item: mini-lesson (≤20 min) → branch test (3–4 Qs, pass ≥ 0.7).
- **Merge** when the last branch item passes: branch `resolved`, parent → `in_progress`, parent gate test rebuilt with
  extra weight on the repaired subtopics. Deterministic. Same as Lite.
- **Parallel branches** (new): if two *different* nodes both pause on the same missing concept, create one shared
  branch and merge into both parents. This is the "which branch will be merged" part and is pure Python (match on
  `concept_ref`).
- **Prune:** if a branch's concept becomes mastered through another route (passed elsewhere), auto-resolve it.
- **Reopen skipped node:** the retention check (§3) can reopen a skipped node as a `review` item.

### 6.6 Learner Monitor formulas (heuristic)
```
pace_ratio       = hours_done_vs_plan_at_today        # 1.0 = on plan
status           = ahead if >=1.15, on_track if >=0.85, behind otherwise
struggle(node)   = 0.4*(1 - best_score) + 0.25*min(attempts-1, 3)/3
                 + 0.2*min(time_spent/est_time - 1, 1)  (clamped >= 0)
                 + 0.15*(branches_opened/2)
                 # >= 0.6 => struggling
engagement       = active_days_last_7 / 7
retention_risk   = f(days since node passed, skipped-by-diagnostic flag, review result)
```
Constants live in `config.py`. Unit-test each with fixed fixtures.

### 6.7 Re-plan (when `behind` for ≥ 7 days or goal parameters change)
1. Heuristic proposal: drop `nice_to_have` nodes lowest-evidence-first until time budget fits.
2. Optional AI: ask Architect to propose a compressed order, **validated by §5** (must_have untouched).
3. Never silently change the roadmap: store as a `decision` with `accepted=false` and show a "Re-plan available" card.
   User accepts → new curriculum `version`; passed/skipped nodes carry over.

---

## 7. LLM routing: 4 providers, different models per task

Keep `complete_json` as the low-level call. Add `llm/router.py` with `generate(task, messages, schema)` that looks up the
task profile. **Model IDs and rate limits stay in `providers.yaml`**; free-tier IDs change often, verify them before you
rely on this table (your current file notes it was researched 2026-10-21).

```yaml
tasks:
  goal_parse:        {prefer: [groq:fast, mistral:small],  json: true,  temperature: 0.1, budget_s: 15}
  skill_synthesis:   {prefer: [gemini:flash, groq:large],  json: true,  temperature: 0.3, budget_s: 60}  # long context
  curriculum_review: {prefer: [groq:large, openrouter:big],json: true,  temperature: 0.2, budget_s: 30}
  deepdive:          {prefer: [groq:large, gemini:flash],  json: true,  temperature: 0.3, budget_s: 40}
  lesson_compose:    {prefer: [mistral:small, gemini:flash, groq:large], json: true, temperature: 0.4, budget_s: 60}
  question_generate: {prefer: [groq:large, gemini:flash],  json: true,  temperature: 0.5, budget_s: 60}
  question_verify:   {prefer: [OTHER_THAN_GENERATOR],      json: true,  temperature: 0.0, budget_s: 30}
  path_diagnose:     {prefer: [groq:large, gemini:flash],  json: true,  temperature: 0.1, budget_s: 12}  # inside test submit
  coach_note:        {prefer: [groq:fast, mistral:small],  json: true,  temperature: 0.5, budget_s: 10}
  intent_route:      {prefer: [groq:fast],                 json: true,  temperature: 0.0, budget_s: 8}
```

Why this split (adjust after you measure):
- **Gemini** for long-context synthesis (many fetched postings in one prompt) and as a second opinion.
- **Groq** for latency-sensitive calls (path diagnosis runs inside test submit, so it must be fast) and reasoning-heavy
  JSON; its 25 rpm cap is what will bite you, so spend it on small/fast tasks.
- **Mistral** for formatting/composition and cheap small tasks (1 req/s tolerates bursts of lesson composition).
- **OpenRouter** as the wide fallback and the independent verifier.
- **Verifier rule:** `question_verify` must use a provider ≠ the one that generated the question. Log disagreement rate
  per provider pair in `agent_runs`; if a provider's questions are discarded >30%, demote it for question_generate.

Router behavior (extends Lite): per-model cooldowns (reuse), per-task budget, one repair attempt on invalid JSON, global
concurrency cap, `LLM_MODE=mock` returns canned fixtures **per task** (add `tests/fixtures/llm/<task>.json`), and every
call is recorded in `agent_runs`. Never leak raw provider errors to the UI.

---

## 8. Web grounding (`services/web.py`)

LLM providers here don't browse, so you need a search + fetch layer behind an interface:

```python
class SearchProvider(Protocol):
    def search(self, query: str, n: int = 8) -> list[SearchHit]: ...
```
Pick one for v1 and keep it swappable (Tavily, Brave Search API, SerpAPI/Serper, or Gemini grounding with Google
Search). Check each one's current free quota and terms before choosing. Put its key in `.env` (`SEARCH_API_KEY`,
`SEARCH_PROVIDER`). `YOUTUBE_API_KEY` for videos.

Fetch: `httpx` + robots.txt check + `trafilatura` for main-text extraction + 8s timeout + 1 MB cap + domain denylist.
Cache in `web_cache` with a short TTL for extracted text and a long TTL for url/title metadata.

Job-market research specifics:
- Prefer **roadmaps, curricula and public job descriptions** surfaced by search over scraping job boards directly
  (many prohibit scraping in their terms). If you reuse your job-automation project's JD fetcher, check it respects the
  same rules.
- Count skill mentions with a **normalized skill dictionary** (`data/skill_aliases.json`: "pytorch"/"torch", "llm
  apps"/"llm applications"…), not raw LLM guesses, so `evidence.mentioned_in` is real data.
- Store `sources[]` on the curriculum so the UI can show "Based on 9 postings/roadmaps".

Prompt-injection hygiene: fetched pages are **data**. Wrap them in delimiters, tell the model to ignore instructions
inside, and never let fetched text reach a tool call or change state. Python-validate all outputs anyway.

---

## 9. Background jobs & progress

Lite's synchronous 90s generation will not survive a multi-agent build. Add a job layer:

- `jobs` table + `FastAPI BackgroundTasks` for v1 (single worker, SQLite OK). Upgrade path: `arq`/RQ + Redis.
- Job types: `build_curriculum`, `build_syllabus(node)`, `build_lesson(lesson)`, `build_questions(node)`,
  `replan`, `verify_questions`.
- Frontend polls `GET /jobs/{id}` every 2s or uses SSE `GET /goals/{id}/events`. Progress payload:
  `{"stage": "researching", "done": 4, "of": 9, "message": "Reading postings…"}`.
- **Lazy by default** so a 12-node curriculum doesn't cost 100+ LLM calls up front:
  - On goal create: *only* the curriculum (≈3–6 LLM calls).
  - On node `pending_diagnostic`: build that node's question pool.
  - On node open: syllabus. On lesson view: that lesson's content. Prefetch the next lesson + next node's pool.
- Idempotent jobs: key = `(type, target_id, version)`; re-running is safe.
- Budget guard: a goal has a daily LLM-call ceiling; when exceeded, serve cached/template and queue the rest.

---

## 10. API additions

```
POST /goals                         {goal_text, deadline?, weekly_hours, profile}  -> {goal, job_id, clarifying_questions?}
POST /goals/{id}/clarify            {answers}
GET  /goals/{id}/curriculum         -> weeks -> nodes (status, est_hours, evidence, sources)
GET  /goals/{id}/events             SSE (job progress, node unlocked, branch opened, replan available)
POST /nodes/{id}/diagnostic/start   -> questions (no answers)
POST /nodes/{id}/diagnostic/submit  -> {outcome: skipped|partial|opened, weak_subtopics, per_subtopic}
GET  /nodes/{id}/syllabus           -> lessons (builds if missing; returns job_id)
GET  /lessons/{id}                  -> content + sources (or job_id if still generating)
POST /lessons/{id}/complete         {minutes_spent}
POST /nodes/{id}/gate/start | /gate/submit   -> result + {outcome: advance|branch_created|retry|merged}
GET  /goals/{id}/monitor            -> pace, struggle per node, coach note
POST /goals/{id}/replan/accept      {decision_id}
GET  /decisions?goal_id=            -> why-log (source + rationale for every agent decision)
```
Never return correct answers or explanations before submit. Keep `X-User-Id` for now but plan real auth before any
public deploy (Lite's own README flags this).

---

## 11. Frontend changes

- **Goal screen:** one free-text box + deadline + weekly hours (+ optional level/background). Replaces cluster picker.
- **Build screen:** live progress ("Reading 9 sources… Clustering skills… Scheduling 12 weeks"), then the roadmap.
- **Roadmap view:** weeks as rows, nodes as cards with status chips (`pending diagnostic`, `skipped`, `learning`,
  `gate test`, `passed`, `paused`), evidence badge ("in 8/10 postings"), branch lanes nested under paused nodes
  (reuse `RouteView`/`MiniMap`).
- **Node screen:** "Test out" (diagnostic) vs "Start learning" choice; daily lesson list; gate-test button that
  unlocks at 80% completion.
- **Lesson view:** formatted content, snippets, videos, **sources list**, "mark complete".
- **Monitor panel:** pace badge, struggle heat per node, coach note, "Re-plan available" card.
- **"Why?" drawer** on any decision (reads `decisions`): "Opened a branch on Event Loop because you missed 3/4
  async questions."
- Keep the existing diagnostic/assessment components; point them at node-scoped endpoints.

---

## 12. Testing strategy

- All agents get **fixture-driven** tests in mock mode (`tests/fixtures/llm/*.json`), including *bad* fixtures
  (cyclic graph, hallucinated node ids, wrong correct_index, duplicate options) to prove validators reject them.
- Property tests for `validate_curriculum` (random DAGs: always acyclic, within budget, must_have preserved).
- State-machine tests for skip / partial / fail / branch / shared-branch merge / reopen / re-plan.
- Heuristic formula tests with fixed numbers (§6.6).
- Contract test: a fake provider returns garbage → every agent falls back and the user still gets a working flow.
- One live smoke test (manual, `pytest -m live`) per provider, excluded from CI.

---

## 13. Milestones (each ends demo-able, tests green, mock mode works)

| M | Deliverable | Acceptance |
|---|---|---|
| M1 | Per-goal graph in DB (`GraphView`), Alembic, role templates, Lite tests still pass via template | Old MERN flow works unchanged on the new tables |
| M2 | `llm/router.py` task routing + `agent_runs` + per-task mock fixtures | Disable provider 1 → task still succeeds via fallback |
| M3 | Curriculum Architect (goal parse + synthesis + validators) with **template/mock only** first, then live; goal screen + roadmap view | "AI Engineer in 3 months" produces a valid weekly roadmap; unrealistic goal gets an honest warning |
| M4 | Job layer + progress UI | Curriculum builds in background with live progress |
| M5 | Web grounding (`web.py`, skills counting) feeding the Architect | Roadmap shows real evidence counts + sources |
| M6 | Assessment Agent: node diagnostic, skip/partial/open, gate tests, generate+verify pipeline | Passing diagnostic skips node; failing opens it; gate unlocks next |
| M7 | DeepDive + Content agents (grounded lessons with sources) | Lesson page cites sources; `grounded:false` fallback works |
| M8 | Path Controller (AI root-cause, shared branches, prune, reopen) + Monitor + re-plan | Demo A–F below |
| M9 | Orchestrator intent router, polish, "why" drawer, cost/latency dashboard | Free-text commands map to fixed actions |

Demo script:
- **A.** Goal text → roadmap built from sources; honest warning if time is too short.
- **B.** Pass a node diagnostic → node `skipped`, dependents unlock.
- **C.** Partial diagnostic → only weak subtopics become lessons.
- **D.** Fail a gate test because of a weak prereq → branch opens → pass → merges back to the same node.
- **E.** Two nodes fail on the same concept → one shared branch merges into both.
- **F.** Fall behind 7 days → Monitor shows "Re-plan available" → accept → roadmap v2 with must-haves intact.
- **G.** Everything above with `LLM_MODE=mock`, and with one provider key disabled.

---

## 14. Risks & honest notes

1. **Free-tier rate limits are your real constraint** (Groq ~25 rpm, Gemini ~15 rpm, etc.). Lazy generation, caching,
   and the verifier step (which doubles question-generation calls) all have to fit in that. Measure calls per goal in
   M2/M4 before building more agents.
2. **Question quality is the weakest link.** Wrong answer keys break the "LLM never grades" guarantee in spirit,
   because the key itself came from an LLM. Cross-provider verification + a visible "report this question" button +
   auto-quarantine after 2 reports is worth the effort.
3. **Web content can be wrong, stale or injected.** Ground lessons in sources, show them, keep a "report" button.
4. **"Skip if you pass a diagnostic" can reward lucky guessing** on 6–8 MCQs. The retention check and the hard-pool rule
   in §3 mitigate it; also don't show a skipped node as "mastered" on a certificate, show "tested out".
5. **Scope:** 7 agents is a lot. The order in §13 gives you a working product at M3 and a differentiated one at M6.
   Don't start M7+ before M6 is solid.
6. **Certificates:** Lite certified a fixed cluster. For free-text goals, certify "completed roadmap: <role>" with the
   list of nodes and whether each was *tested out* or *learned*.

---

# 15. Prompt for Claude Code (copy-paste)

```
You are extending the existing AdaptiveAI Lite repo into AdaptiveAI Full.

Read first, in this order: README.md, docs/SPEC.md, docs/FULL_SPEC.md (authoritative for everything new),
backend/app/engine/*.py, backend/app/llm.py, backend/app/planner.py, backend/providers.yaml.

Non-negotiable rules (inherited from Lite):
1. LLMs propose, Python validates. LLMs never grade, never decide pass/fail, mastery, unlocking or certificates.
2. Every LLM-backed feature has a deterministic/mock fallback. `LLM_MODE=mock` must keep the whole app and all tests
   working with no network. Tests must never call real providers.
3. Every agent returns AgentResult(data, source, rationale) and is logged to agent_runs.
4. The orchestrator is deterministic Python, not an LLM.
5. Never send the learner's name or id to a provider.
6. Never return answer keys before submission.

Work milestone by milestone (FULL_SPEC.md section 13). Do ONE milestone per session:
- Before coding, write a short plan listing files you will create/change and the tests you will add.
- Implement, then run the full test suite (`python scripts/test_all.py`). Fix until green.
- Do not start the next milestone. Summarize what changed, what's untested, and any decisions you made that FULL_SPEC.md
  didn't cover (append them to docs/DECISIONS.md).
- Do not rename or delete Lite behavior until the milestone says so; keep the MERN flow passing through the role-template
  path.

Start with M1: introduce per-goal graph storage (nodes, node_edges, subtopics), a GraphView with the same interface as
engine/graph.py, Alembic migrations, and the MERN graph as a role template. Existing tests must pass unchanged
(adapt only the fixtures that build goals).
```

Suggested per-milestone follow-up prompt:
```
Proceed with M<N> from docs/FULL_SPEC.md. Follow the same rules and process. Include bad-fixture tests proving each
validator rejects malformed LLM output, and a fallback test with a fake provider that always fails.
```
