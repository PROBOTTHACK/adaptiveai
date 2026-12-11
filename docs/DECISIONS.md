# Decisions not covered by FULL_SPEC.md

Appended per milestone. Newest at the bottom.

## M1: per-goal graph in the DB (2026-12-09)

1. **Scope of the M1 schema.** Only `curricula`, `nodes`, `node_edges`, `subtopics` were added. The other FULL_SPEC §4
   changes (`goals.goal_text/parsed/curriculum_status/horizon_weeks`, `path_items.node_id`, `lessons`, `jobs`, …) land with
   the milestone that uses them, each as its own Alembic revision.
2. **`node_edges.position`** (not in the spec): stores the declared prerequisite order. Lite tests draw questions from the
   *first* two prerequisites, so the order is behaviour, not cosmetics.
3. **Node keys = Lite concept ids.** `PathItem.concept_id`, `Mastery.concept_id`, question pools and lesson cache keep
   using the string key; `GraphView` maps it to the goal's node. No `node_id` FK on path items yet (M6).
4. **MERN template mapping.** A MERN goal's curriculum = the cluster's concepts as `must_have` nodes + their transitive
   prerequisites as `nice_to_have`, `est_hours = HOURS_PER_ITEM`, no subtopics, no weeks. This matches Lite: the
   certificate requires the cluster's concepts (= must_have) and the planner may drop prerequisites (= nice_to_have).
   Certificates still check the goal's `cluster_id` once; the mastered set is now read from the goal's must_have nodes.
5. **Role template source.** The `mern` template is generated from `webdev_graph.json` in `app/role_templates.py`
   instead of a copied `data/role_templates/mern.json`, so the catalog (also imported by the frontend and checked by
   `check_data.py`) has one source. M3's other templates can be JSON files in `data/role_templates/`.
6. **GraphView interface.** Same method names as `engine/graph.py`; `cluster_concepts()` / `target_concepts()` accept and
   ignore a cluster id (the goal defines its graph); added `core_concepts()` and `node_subtopics(key)`. The algorithms moved
   into a `graph.Graph` class shared by the static catalog and `GraphView`; `graph.py`'s module functions are unchanged.
7. **What still reads the static catalog:** `/clusters`, certificate cluster names, the question bank, `llm.py` lesson
   prompts/template lessons, `planner.py` and `questions.py` prompts. For template goals they are identical to the goal's
   graph; they move to the goal's graph when generated curricula arrive (M3/M6/M7).
8. **`check_plan`** (structural graph checks: keys, priorities, known/self prereqs, cycle, at least one must_have) runs on
   every stored plan. It is the base of M3's `validate_curriculum`; it rejects rather than repairs (no edge dropping yet).
9. **Old goals.** Goals created before M1 get the MERN template stored on first use (`view_for_goal`), not in a data
   migration, so migrations never import app code.
10. **Migrations.** `0001` = the Lite (L5) schema, `0002` = the graph tables. The API runs `db.migrate()` on start (and
    `seed_demo.py` too): an unversioned database is stamped `0001` (Lite tables only) or `head` (already has every table,
    e.g. built by `init_db`) before upgrading. Tests keep using `init_db` (`create_all`) on in-memory SQLite;
    `test_migrations.py` checks that `upgrade head` equals the models. Pre-L5 databases are still unsupported (as before).
11. **New dependency:** `alembic` (requested by FULL_SPEC M1).

## M2: LLM router + agent_runs (2026-12-09)

1. **`app/llm.py` became the package `app/llm/`** (`__init__.py` = the old module, `router.py` new) so the router lives at
   `llm/router.py` as FULL_SPEC §7 says while `from app import llm` and `llm.complete_json` keep working.
2. **Task profiles in `backend/llm_tasks.yaml`**, a sibling of `providers.yaml` (whose list format and model IDs are
   unchanged and pinned by a test). `prefer` names providers, not model tiers (`groq:fast` etc. are not used): each
   provider keeps walking its own `model` + `fallback_models` chain. Providers not named in `prefer` follow in
   `providers.yaml` order, so every task keeps the wide fallback.
3. **Lite tasks are `lesson`, `path_plan`, `path_review`, `question_generate`**, with the old provider order and budgets
   (90/45/12/90s) and temperature 0.4. `config.py` and `llm.LESSON_BUDGET_S` read the budgets from the yaml (one source).
   SPEC §7's `lesson_compose` (Mistral first) is the grounded M7 lesson; the other SPEC tasks get profiles and fixtures
   with the milestone that calls them, so no unused config ships now.
4. **`question_verify`** profile: `exclude_generator: true`; `generate()` raises if the caller does not name the
   generator, and never sends the task to it. If only the generator is available the result is "unverified"
   (`data=None`). Disagreement logging per provider pair and the >30% demotion are M6 (they need the pipeline).
5. **Mock mode.** The router serves `tests/fixtures/llm/<task>.json` (validated against the task schema; a broken fixture
   -> fallback, error `bad_fixture:...`). The Lite features keep their own mock short-circuit (template lesson, standard
   path, question bank) because "behaviour unchanged" is pinned by tests; the fixtures serve the M3+ agents and tests.
6. **AgentResult** (`app/agents/__init__.py`): frozen dataclass `(data, source, rationale)`; `source` = provider name,
   `mock` or `template`. Nothing valid -> `fallback()` if the caller passed one (source `template`), else `data=None`.
   `rationale` is copied from the output's `rationale` field when it has one.
7. **`agent_runs` rows ride on the caller's session.** `router.log_to(db, goal_id)` (a context variable) tells the
   router where to add the row; the caller's commit saves it. Used by `get_lesson`, `warm_pool` and the diagnostic /
   test-submit routes (planner). A separate session would fight SQLite's single writer during a request. A call made
   with no session (scripts, unit tests) is only written to the log. A rolled-back request loses its row.
8. **Errors are codes**: `no_provider`, `all_failed`, `budget`, `busy`, `bad_fixture:<Type>`, `crash:<Type>`.
   Provider messages are never stored or returned. A crash (unexpected exception) is logged and re-raised, because the
   existing callers already catch it and a test pins that `generate_lesson` raises.
9. **Concurrency cap**: one process-wide `BoundedSemaphore(max_concurrency=4)` around each generation (all providers of
   one call). Waiting for a slot counts against the task budget; no slot within the budget -> fallback (`busy`).
10. **`complete_json`** gained two optional keyword arguments: `temperature` (from the profile) and `meta` (filled with
    model, token usage and the error code for `agent_runs`). Positional use is unchanged. Tokens add up over every
    attempt of the call (repairs and failed providers included).
11. **`goal_id`** is set for planner calls (known from the route); lesson and question-pool rows have none, because
    lessons and pools are cached per concept, not per goal.
12. **Test changes forced by the new revision**: `test_migrations.py` now expects head `0003`, and its "Lite database"
    fixture excludes `agent_runs` as well as the graph tables. No other existing test changed.
13. **Stamping unversioned databases by the tables present.** `db.REVISION_TABLES` lists the tables each revision
    creates; `migrate()` stamps the newest revision whose tables (and all older ones') exist, then upgrades. Before, an
    M1 `create_all` database (graph tables, no `agent_runs`) was stamped `0001` and failed on `0002`. Every new revision
    must be registered there; a test checks the list covers exactly the models.
14. **Live smoke test** (`tests/test_live.py`, FULL_SPEC §12): marker `live`, deselected by `pytest.ini`
    (`-m "not live"`), so `test_all.py` never calls a provider. Only `live` tests keep the `.env` keys. One fixed tiny
    `path_review` prompt per provider with a key (no learner data), 60s budget, asserts an `ok` `agent_runs` row.

## M3: Curriculum Architect (2026-12-09)

1. **Roadmap-only free-text goals (user decision).** A free-text goal is `goals.kind = "roadmap"`: it gets a validated
   weekly roadmap but no diagnostic, lessons or tests until M6. The MERN track picker stays as a second tab ("MERN
   tracks"), so the Lite flow and its tests are unchanged. Track-only routes (`/diagnostic`, `/path`) answer 409 for
   roadmap goals; item routes can't be reached (no items).
2. **Four role templates** in `data/role_templates/*.json` (AI Engineer, Data Analyst, Backend Developer, Full-stack
   Developer (MERN)): `{name, role, aliases, default_weeks, job_ready, nodes}`. Matched by whole-word alias, longest
   alias wins. The Full-stack template reuses the Lite concept ids as node keys (M6 can then reuse the question bank).
   The Lite per-cluster `mern` template is unchanged. `check_data.py` validates every template (must fit its default
   horizon at 10 h/week with nothing cut).
3. **Mock mode = heuristics + templates, not fixtures.** The `goal_parse` / `skill_synthesis` fixtures return one fixed
   answer, which would make every typed goal the same; they are used by router and agent tests. A role without a
   template fails in mock mode with a 422 that lists the available roles (no "generic" roadmap is invented).
4. **Time frame precedence:** deadline field > duration in the text (`in 3 months` = 13 weeks; months = 52/12 weeks,
   rounded) > the LLM's `horizon_weeks` (live) > 12 weeks. The LLM never overrides the text or the form. The role from
   the text's template wins over the LLM's role; the LLM's role can still pick a template when the text matches none.
5. **Validator details FULL_SPEC leaves open:**
   - Rejected (ValueError -> template fallback, or 422 when there is none): < 6 nodes, empty/duplicate slug keys,
     unknown prerequisites, priority/kind outside the enums, est_hours not in (0, 200], no must_have node. The same
     checks run in the pydantic schema so the router's one repair attempt can fix them.
   - Repaired: cycles (drop the edge whose prerequisite has the least `evidence.mentioned_in`, ties -> the last declared
     edge), self-prerequisites, titles (URLs removed, <= 80 chars), summaries (<= 300), subtopics (deduped, <= 8).
   - Budget: scale every node's hours to max(60%, budget/must), then demote must_have *leaves of the core graph*
     (lowest evidence, then latest in the roadmap) to nice_to_have, then drop optional leaves while total hours exceed
     weeks x hours or the schedule ends after the deadline. Projects are never demoted or dropped. A plan "fits" when
     nothing was scaled or demoted and no core topic was dropped; leaving optional topics out is still reported.
   - Node cap = clamp(2 x weeks, 6, 24); over it, optional leaves go first, then core leaves.
   - Schedule: greedy fill in topological order (projects as late as their dependents allow), <= weekly hours per
     week; a project starts on a fresh week; a node may span weeks (`week_start`..`week_end`).
   - Job-ready goals without a project get a generated "Capstone project" node depending on the core sinks.
6. **Storage:** `goals` gained `kind`, `goal_text`, `parsed` (JSON, incl. `fits`), `curriculum_status`,
   `horizon_weeks`; `nodes.kind`; `curricula.warnings` (learner-facing strings). Roadmap goals store
   `cluster_id = <template name> | "custom"` (the column stays non-null for the Lite code). Alembic `0004` is
   column-only; `db.REVISION_TABLES` now also lists `"table.column"` entries so unversioned databases are stamped right.
7. **Synchronous build** inside `POST /goals` (live: up to 15 s + 60 s budgets) until M4's job layer. A failed build
   rolls back: no half-built goal is stored (its `agent_runs` rows go with it). The frontend waits up to 110 s and says
   so after 4 s.
8. **Curriculum source** stored as the provider name (`gemini`) or `template:<name>`; the model is in `agent_runs`.
9. **Frontend:** the roadmap view is opened with `roadmapId`, not `goalId`, so a roadmap goal never becomes the nav's
   active goal (the nav loads `/path`, which a roadmap goal doesn't have). The goal form opens on "Describe your goal".

## M4: job layer + progress UI (2026-12-09)

1. **Jobs run on FastAPI BackgroundTasks** with one API worker and SQLite (FULL_SPEC §9), no queue service. The job row
   (`jobs`, Alembic `0005`) is the source of truth; `orchestrator.run_job(bind, id)` opens its own session and only
   runs a job that is still `queued`, so a double call does nothing.
2. **Idempotency key** `"<type>:<goal>:<attempt>"`: enqueueing the same key returns the existing job; a rebuild after a
   failure uses the next attempt number. A rebuild while a build is running returns the running job.
3. **Fast checks stay synchronous.** A past deadline, or (mock mode) a role without a template, is still a 422 from
   `POST /goals`, so those mistakes never create a goal. Everything slow runs in the job.
4. **Four fixed stages** (reading, designing, checking, scheduling) with `done/of`; each progress update is committed so
   polls see it. The agent reports stages through an optional `progress` callback; its result is unchanged.
5. **Learner-safe errors only.** A `ValueError` from the agent (e.g. no roadmap for this role) is shown as is; any other
   exception is logged and the job shows a generic "Something went wrong… Try again." A failed build rolls back a
   half-stored curriculum; `agent_runs` rows and progress already committed stay.
6. **Restart recovery:** at API start, queued/running jobs are marked failed ("interrupted by a server restart") and
   their building goals `failed`. Safe because there is exactly one worker.
7. **Daily LLM ceiling per goal** (`GOAL_DAILY_LLM_CALLS`, default 60, UTC day) is checked in `router.generate`: it
   counts the goal's non-mock `agent_runs` rows today (blocked calls excluded) and, when reached, skips providers and
   uses the fallback with error `goal_budget`. Calls without a goal are not capped.
8. **Polling, no SSE.** The frontend polls every 2 s (`lib/jobs.js`), stops after 3 minutes with a "you can leave this
   page" message; the job keeps running. Question-pool warming stays on plain BackgroundTasks until M6.

## M5: web grounding (2026-12-09)

1. **Tavily is the search provider (user decision).** Its results carry each page's extracted text, so v1 fetches and
   parses nothing itself: no new dependency (httpx only), no robots.txt/HTML handling. `SearchProvider` stays a small
   Protocol so another provider can be swapped in. Key: `SEARCH_API_KEY`; `SEARCH_PROVIDER=sample` forces samples.
2. **Sample sources in mock mode (user decision).** Each role template ships 6 hand-written sample postings/roadmaps
   (`data/web_samples/`, `example.com` URLs) so evidence is visible offline. The UI labels them "Sample sources" and
   does not link them. Live mode falls back to them when search fails or finds nothing; a role without a template
   then has no evidence (`evidence_kind: none`).
3. **Evidence is counted by Python only.** `engine/skills.py` matches whole-word aliases from `skill_aliases.json`
   (49 skills); role-template node keys are pinned to skills, other nodes are matched by title and key (subtopics
   were too noisy). A node's `mentioned_in` = sources mentioning any of its skills; projects get no evidence.
   Anything the LLM puts in `evidence` is discarded (the pydantic plan has no such field, and counting overwrites it).
4. **Prompt-injection hygiene, stricter than §8:** page text never reaches a prompt. `skill_synthesis` gets only a
   table of our dictionary's skill labels with counts ("SQL: 4 of 6") and a rule: mentioned in ≥ half → must_have.
5. **Privacy:** search queries are built from the parsed role name only (sanitized, ≤ 80 chars), never the goal text,
   the learner's name or id.
6. **Limits:** 2 queries × 8 results, ≤ 10 sources after dropping denylisted hosts (job boards that forbid scraping,
   social sites), duplicates and empty pages; ≤ 20k characters per page; 10 s timeout; any error → no web sources
   (logged), never a failed build. Searches are cached 7 days per provider+query in `web_cache` (Alembic `0006`, which
   also adds `curricula.sources` and `curricula.evidence_kind`). Searches don't count against the daily LLM ceiling.
7. **Build stages are now five** (reading, researching, designing, checking, scheduling).

## M6: Assessment Agent (2026-12-09)

1. **Mock banks (user decision):** the MERN roadmap reuses the 80 Lite questions (same ids) tagged by subtopic, plus 6
   new ones for subtopics the Lite bank didn't cover; a new AI Engineer bank has 84 questions (7 per topic). Data
   Analyst and Backend roadmaps answer 409 "Tests for this roadmap need live mode" in mock mode. Banks live in
   `data/node_banks/<template>.json`, keyed by node key and subtopic key (`s0`, `s1`, ... in template order), and are
   used for any roadmap whose `cluster_id` is that template (also LLM-designed ones, when node keys match).
2. **Before M7 (user decision):** an opened topic shows its subtopics as a study checklist (weak ones first and
   flagged; after a partial skip only the weak ones) and the gate test is available at once. M7 adds lessons and the
   80%-of-lessons rule.
3. **Thresholds** (FULL_SPEC §3): diagnostic skip >= 0.75 with no subtopic < 0.4; partial >= 0.5; weak subtopic < 0.75;
   gate pass >= `PASS_OVERALL` (0.7). A failed gate keeps the topic open/partial with updated weak subtopics; the retry
   draws unseen questions, weak subtopics first. Remedial branches are M8.
4. **Spaced review:** each gate test adds one question from a random earlier passed/skipped topic, labelled "Review",
   reported in the result and stored on the attempt, never counted. Acting on a missed review (reopen as a review
   lesson) and the anti-gaming hard pool after 3 skips in a row are deferred to M8 (they need the Monitor and
   difficulty tags).
5. **Separate router tasks** `node_questions` / `node_verify` instead of extending Lite's `question_generate` /
   `question_verify`, so the Lite MERN track keeps its prompts and schemas. Verification is **one** blind call for the
   whole set (`BlindAnswers`), on a provider other than the generator (`exclude_generator`); a wrong-length answer
   list discards everything. A pool needs >= 6 verified questions covering every subtopic.
6. **Pool scope:** `template:<name>` for template-sourced roadmaps (shared by all learners on it), `cur:<id>` for
   LLM-designed ones. Pools are built lazily: a background job per topic when it becomes ready (live mode), and on
   demand when a test starts without one ("Preparing your questions…", polled). `jobs.enqueue_next` reuses a queued,
   running or done job and retries after a failure with the next attempt number.
7. **Separate tables** `node_states`, `node_attempts`, `node_question_pools` (Alembic `0007`) instead of extending Lite's
   `path_items`/`test_attempts`, so the Lite MERN track flow and its tests are untouched. Endpoints use node ids of the
   active curriculum (`/nodes/{id}/...`), owner-checked through curriculum and goal; a topic of an older curriculum
   version is a 404.
8. **Certificates for roadmaps** are not part of M6: a finished roadmap shows "Roadmap complete".

## M7: DeepDive + Content agents (2026-12-09)
1. **Syllabus per goal** (`node_syllabi.scope = goal:<id>`), not shared like question pools: lessons are sized to the
   learner's daily time (weekly_hours x 60 / 5) and lesson progress refers to lesson keys, so the first syllabus
   served is kept (heuristic included). Lesson *content* is shared per curriculum/template scope and level.
2. **Python sizes the plan:** the DeepDive proposal (subtopic given by number) must cover every subtopic with a
   `lesson`, have unique keys, 3 objectives and 2 search queries per lesson, at most 12 lessons; minutes are clamped
   to [10, daily] and scaled to the topic's est_hours when the total is off by more than 30%. Otherwise: heuristic.
3. **Gate at 80%** of the *listed* lessons (`ceil(0.8 n)`). A partial topic lists only weak-subtopic lessons plus
   topic-wide ones; a failed gate can add weak subtopics, so more lessons must be done before the retry.
4. **Grounding with page text (user decision), with safeguards:** top 4 pages from the lesson's 2 search queries,
   trimmed to 2,500 words, in `<source id=n>` blocks declared as data; no tools; schema-validated output; every cited
   id must be one of the given sources and a grounded prompt must cite at least one, else the lesson is rejected
   (template). Page text stays in the request and M5's 7-day `web_cache`; stored lessons keep {title, url,
   contributed} only.
5. **`grounded:false`** for: no pages (composed from model knowledge, stored), and template lessons (mock / any LLM
   failure, not stored, retried by the next live build). Snippets are always `verified: false` (no code execution).
6. **Videos:** a YouTube search URL from the lesson's first search query (user decision; no API, no key). The
   frontend only links URLs of that exact form.
7. **Jobs:** live mode queues `build_syllabus` when a topic opens; it prefetches lesson 1 (`build_lesson`), and opening
   a lesson prefetches the next. While a job runs the API answers `{status: preparing, job_id}`. Mock mode builds
   everything synchronously.
8. `lesson_progress.minutes_spent` is the time the lesson page was open (0-600, validated); it is recorded, not used
   by any rule yet.

## M8a: Path Controller (2026-12-09)
FULL_SPEC M8 is split (user decision): M8a = Path Controller (demos D, E, prune, reopen); M8b = Learner Monitor, coach
note and re-plan (demo F).
1. **Weak prerequisite = the gate's review question.** Topics only unlock once their prerequisites are passed or
   skipped, so §6.2's "prereq score < 0.5 and not passed" can't happen on a roadmap. Instead the uncounted review
   question now comes from a direct prerequisite when one has questions, and a wrong answer there is the gap signal.
2. **Decision table** (§6.3, `engine/path_control.py`): weak prerequisite -> `branch_prereq`; a subtopic below 0.5 in
   this and an earlier failed topic test -> `branch_micro` (up to 3 subtopic refreshers); score >= 0.6 with nothing
   below 0.5 -> `retry`; otherwise `retry_with_focus` (the M6/M7 behaviour). Refreshers never branch again (depth 1);
   the 3rd failed try on one refresher stores a `struggling` decision for M8b.
3. **A branch = refresher items** (user decision: mini-lesson + 3-4 question test), not a new curriculum node. Their
   questions come from the prerequisite's pool, or this topic's pool with the subtopic first; the lesson is the M7
   Content Agent's (template in mock). The test opens after "Mark read".
4. **Shared branches:** at most one open item per goal and concept ref (`node:<key>`, `sub:<node>:<s>`,
   `new:<slug>`), linked to every waiting topic (`remedial_links`). Pure Python match on the ref.
5. **Merge:** when every item linked to a paused topic is passed or pruned, the topic returns to the status it had
   (`paused_from`), with the repaired subtopics first in its weak list, so the next gate weighs them. Lessons done
   before stay done. A paused topic's lessons stay readable; its gate is blocked.
6. **Prune:** an open item is pruned when its concept was passed another way: a passed `node:K` refresher or K's own
   topic test covers `node:K`/`sub:K:*` items. A `new:` item whose questions could not be generated is pruned too, so
   its topics are never stuck. On today's graphs pruning is rare; it is mostly a safety rule.
7. **Reopen:** a missed review question on a topic skipped by diagnostic creates an unlinked `review` item (shown as
   "Quick reviews"); the topic stays skipped and nothing is paused. The anti-gaming hard pool (§3) is not built.
8. **AI root cause** (router task `root_cause`, live, branch actions only): candidates are the direct prerequisites
   and this topic's weak subtopics; up to 3 causes, at most 2 `new:` ones with titles <= 60 characters. The schema
   checks shape; `validate_root_causes` checks the refs against the candidates. The call is synchronous inside the
   gate submit (15 s budget) and logged to `agent_runs`. The prompt has wrong question stems, scores and the level;
   never answer keys or the learner.
9. **`decisions`** stores every Path Controller decision (branch, retry, merge, prune, reopen, struggling) with source
   and rationale; M8b and M9's "why" drawer read it. No endpoint yet.

## M8b: Learner Monitor + re-plan (2026-12-09)
1. **Pace** = done hours / planned hours. Planned: each topic's hours spread evenly over its scheduled weeks, counted
   from the roadmap's first curriculum (kept across re-plans). Done: finished topics' hours + the completed share of
   listed lessons for topics being learned. Under 1 planned hour the learner is on track.
2. **Snapshots:** one `pace` row per goal and day in `learner_signals`, written when the roadmap's Monitor is viewed
   and after lesson completions and test/refresher submits (never failing those requests). `behind_days` = the
   current run of "behind" snapshots; days without a snapshot inside the run count (an idle learner is not on track).
   Events stored: behind/ahead (on change), struggling (first time per topic), idle (>= 3 days, once a day).
3. **Struggle** follows §6.6 exactly (no test yet counts as best score 1.0); a topic the Path Controller flagged
   `struggling` (M8a) is struggling too. Retention risk: missed review -> 1.0, else days/30 (x1.5 if skipped, /2 after
   a correct review). Retention is reported, not acted on.
4. **Coach note (user decision):** live = router task `coach_note` (numbers and topic titles only), cached per goal per
   day; mock or failure = a template. The suggested action is advice only: Python applies nothing from it.
5. **Re-plan trigger is the rule, not the note:** behind for `REPLAN_BEHIND_DAYS` (7) days. Heuristic: remaining
   topics must fit weeks left x weekly hours; optional leaves are dropped lowest-evidence-first (M3's `_drop`) and the
   rest is rescheduled from the current week. No offer when nothing optional can go, so must-haves are never touched
   (no scaling or demotion either). Live mode may propose `{order, drop}` (`replan_order`); `check_proposal` validates
   (only optional topics nothing kept needs; order respects prerequisites), else heuristic.
6. **Offers are decisions** (`kind replan`, `accepted=false`) with a digest of curriculum + statuses: progress since
   the offer makes it stale (accept -> 409, a fresh offer is made). "Not now" snoozes offers for 7 days.
7. **Accept** stores a new curriculum version with the **same `source`** (template-scoped question pools keep
   applying), copies `cur:<old>` pools and lessons to `cur:<new>`, and carries node states, lesson progress and open
   refresher links by topic key. Old attempts stay on the old version's nodes (history; the new version's topic tests
   start without "seen" questions).
8. **Demo F** uses `scripts/seed_demo.py --behind` (user decision): no time override in the app; tests patch
   `agents.monitor.today`.

## Fix: live roadmaps for roles without a template + LLM trace (2026-12-09)
Symptom: "data science in 3 months" (live) failed after ~60 s with "Try one of: ...". Cause: `skill_synthesis`
(budget 60 s, Gemini first) spent the whole budget on one slow request (per-request timeout was also 60 s), Groq was
never tried, there is no Data Scientist template, and the failed call's `agent_runs` row was rolled back with the job.
1. **Per-request cap** `call_s` in `llm_tasks.yaml` (skill_synthesis: 50 s, budget 150 s since it is a background job,
   Groq first). A timeout or network error skips that provider's other models for the request; a 429/5xx still tries
   its next model (free-tier limits are per model). Prompt asks for 6-16 compact topics.
2. **Specific error codes** in `agent_runs.error` and `router.last_error()`: `timeout:<provider>/<model>`,
   `http_429:...`, `http_5xx:...`, `invalid:...`, `network:...`, `budget`, `cooldown`, `no_provider`.
   `orchestrator._failed` re-adds pending `agent_runs` rows after its rollback.
3. **Honest error (live, no template):** "Our AI planner couldn't design a roadmap for X right now (<reason>). Try
   again in a minute." Mock mode keeps "Try one of ...". No closest-template guess (user decision).
4. **Learned role templates (user decision; became M8c role packs):** a validated AI plan for a role without a
   hand-written template is saved as JSON (gitignored runtime data) and reused for that role in any mode, with no
   AI call; each learner gets their own fit. Stored: role, topic nodes, provider, date, reuse count. Not stored: goal
   text, profile, the AI's rationale (it addresses the first learner). Matching: word stems of 5 letters
   (`role_key`) or hand-added aliases. Never overwritten (delete to refresh); a broken file is skipped. Source
   `learned:<name>`; question pools and lessons are shared per role like `template:` ones. Hand-written templates
   still win; roles that have one are never saved.
5. **LLM trace** (`llm/trace.py`, `LLM_TRACE`, `LLM_TRACE_FILE`): JSONL per provider request (prompts, raw
   response up to 4000 chars, outcome, latency, tokens) and per job stage; mock calls too (with their prompt). Never
   headers or keys. Local dev aid; `scripts/llm_trace.py` reads it. Tests write it to tmp_path.
6. The console 404 was `/favicon.ico`; index.html now has an inline SVG icon.

## M8c: one product: AI-built roadmaps work like MERN (2026-12-10)
User's vision: hand-written MERN is one curriculum; for any other goal an agent builds the same thing (graph, tests,
branches, certificate) in the same screens, and what the AI designs is saved like `app/data/` and reused.
1. **Role packs** (`role_packs.py`, `LEARNED_DIR` = `backend/learned/<name>/`, gitignored): `template.json`,
   `bank.json`, `sources.json` in the `app/data` formats. Lookup: hand-written -> pack -> generate (live) /
   placeholder (mock). Runtime data never goes into `app/data/` (reviewed code); promotion is a manual copy.
   Created after `validate_curriculum`; verified pools (lint + blind check) are appended by `warm_pool` for
   `learned:` scopes, deduplicated by stem, ids re-numbered `<key>_p<n>`. Templates are never overwritten; legacy
   `backend/learned_templates/*.json` files are moved into packs on first load. Goals built from or creating a pack
   get `cluster_id = learned:<name>` (so the pack bank resolves); names are at most 30 characters.
   Not in packs: syllabi (DeepDive sizes them to each learner's daily time) and lessons (already shared in the DB per
   `learned:` scope).
2. **Placeholder questions** (`engine/placeholder_questions.py`, mock mode only, no other source): three per subtopic
   from the topic and subtopic titles, ids `<key>_ph<n>`, flagged `placeholder` in node detail and test start and
   labelled in the UI. They replace M6's "needs live mode" block (rule 2: every LLM feature has a fallback). Same
   grading and rules. Refreshers use them too.
3. **Same path shape:** `GET /goals/{id}/path` serves roadmaps (`roadmap_path.py`): topics as main items (status map
   pending_diagnostic->available, open/partial->in_progress, paused, passed/skipped->passed + `skipped`), the
   refreshers linked to a topic as its branch (active while it is paused with an open refresher), mastery confidence =
   best test score, pacing from topic hours, `graph`, `version`, `goal_certificate`. Tracks gain `graph` too. A
   roadmap still building -> 409.
4. **Certificates for roadmaps:** when every must-have topic is passed or skipped (`node_assessment.goal_complete`),
   Python sets the goal completed and issues one certificate per learner and role (`cluster_id = roadmap:<role
   slug>`, `title` = role; Alembic `0011`). Checked after gate/diagnostic submits and project completion (merges
   only reopen topics). PDF and verify use the title.
5. **Frontend:** `lib/model.js` holds the pure view model over a graph object (`makeGraph`); `lib/graph.js` adds the
   MERN catalog as fallback. Map, route, panel, mini-map, up next, credentials read `model.graph`. Roadmap goals open
   the dashboard once built (the build screen stays on the roadmap page), topic/refresher actions route by goal kind
   (`rem<id>` = refresher). Fixed: `api.js` had `startTest`/`submitTest` twice, so roadmap tests called the MERN
   endpoints in the browser (a test now forbids duplicate keys).
6. **Monitor dates are UTC** (`agents.monitor.today`), like the stored timestamps: a roadmap created just after local
   midnight is no longer counted as a day old.

## M9a: "Why?" drawer + AI usage page (2026-12-10)
1. **Split M9** (user's choice): M9a = drawer + usage page (read-only), M9b = intent router.
2. **The drawer reads what exists**: `decisions` (Path Controller, re-plans) plus the topic's submitted
   `node_attempts`, explained with the engine's own thresholds (`engine/node_assessment.py`, imported, not copied).
   Titles and rules come from one table (`why.KIND_TEXT`); `ai` = the source is a provider, not `heuristic`. Never
   prompts, questions or answer keys. Track (MERN) goals return `[]`.
3. **Usage page = `agent_runs` + the trace, no new table.** `engine/usage.py` (pure) is shared by `GET /usage` and
   `scripts/llm_trace.py --stats`, so both show the same numbers. Flags: failing (>= 3 calls, >= 30% not ok), slow
   (p95 over the task's `budget_s`), fallback-heavy (>= 50%). Trace slots show models that fail even when a fallback
   answered. Only the caller's own goals are counted.
4. **Chart colours** (ok / fallback / failed: `#0e8a63`, `#e0a019`, `#c2334f`) pass the dataviz palette checks; amber is
   under 3:1 on white, so the chart has a legend, hover/focus tooltips and a table view.

## Per-model AI usage + provider refresh (2026-12-10)
1. **`llm_requests` (Alembic `0012`)**: one row per provider HTTP request (provider, model, task, goal, attempt,
   HTTP status, outcome, latency, tokens). `agent_runs` kept one row per task and only with a DB session in context,
   so MERN-track calls and models that failed before a fallback were invisible. Written by `llm/requests_log.py` in
   its own short session (never the caller's transaction, never raises); tests swap the sink for a list.
2. **4xx keep their code** (`http_401/403/404/400`) instead of `error:HTTPStatusError`, so "bad key", "no access" and
   "model gone" can be told apart. A model with only 4xx answers is flagged `rejected`.
3. **Usage scope**: "Whole app" (default on the page) or "My goals"; requests without a goal (MERN lessons, packs)
   only appear in "Whole app". Name-only login MVP: nothing here is another learner's private data.
4. **Providers checked live** (`scripts/check_providers.py`), not from blog posts (they disagreed). Kept only models
   that answered 200 or exist but were overloaded (503). Removed: Groq `llama-3.1-8b-instant` (404), Gemini
   `gemini-2.5-flash-lite` (404, retired). OpenRouter: new free JSON-mode IDs; its key had expired (user renews).
   Mistral disabled (401 everywhere) and removed from `llm_tasks.yaml` preferences.
5. **OpenRouter removed** (same day, user decision; its key had expired): live = Groq + Gemini only. Blind
   verification (`question_verify`, `node_verify`) prefers Gemini.
   Both entries stay commented in `providers.yaml` to re-enable with a key.

## M9b intent router (2026-12-11)
1. **Propose, then confirm.** A typed request becomes ONE action from a fixed list (`engine/intent.ACTIONS`); the
   proposal is stored as a `decision` (kind `intent`, accepted=false) and nothing changes until the learner presses
   the button. Confirming twice is refused (409). The LLM never grades, unlocks or edits the roadmap.
2. **Python checks every proposal** (`engine/intent.validate`): topic keys must exist (a made-up key -> the keyword
   rules), a test-out is only offered while the topic is `pending_diagnostic` (else "open" with the reason), weekly
   hours 1-80 like `validate_curriculum`. If the model says "unknown" but the keywords found an action, the keywords
   win. Mock mode uses the keyword rules only (a fixed fixture would answer every request the same).
3. **Prompt** = the typed text + topic keys and titles. No learner name, scores or answers.
4. **"Redo my plan" forces a re-plan offer** (`replanner.offer(force=True)`) without the "behind N days" wait. A pending
   offer for the current roadmap state is now shown on the Monitor panel whatever the pace (so a requested offer
   stays visible); "Not now" still dismisses and snoozes as before.
5. **Weekly hours** change only `goals.weekly_hours`: lessons not built yet are sized to it; the schedule shown uses it.

## Daily caps (2026-12-11)
1. **Two sources.** A configured `daily_caps` per model (Groq: 1,000/day per model from its rate-limits page,
   per organisation) counted from `llm_requests`, and a learned one: a 429 whose body names a daily quota
   (`per day`, `PerDay`, `RPD`, `daily`) is stored as outcome `http_429_day` and exhausts the model until its reset.
   Gemini's per-model numbers are only in AI Studio, so Gemini relies on the learned cap.
2. **Counted:** every request that reached the provider (also errors and 429s); not timeouts or network errors.
   Seeded once per quota day from `llm_requests` (survives restarts), then counted in memory.
3. **Reset time** = midnight at `reset_utc_offset` hours (Groq 0, Gemini -8). No timezone library (Windows has no tz
   database without `tzdata`); daylight saving is ignored, so Gemini comes back at most an hour late.
4. A capped model is skipped without a request; when every model is capped the task uses its fallback at once
   (`meta.error = daily_cap`). A daily 429 is not flagged `rejected` on the usage page (it is a limit, not a bad key).


## M10a: anti-gaming hard pool (2026-12-11)
1. **`difficulty`** (`easy|medium|hard`) is an optional field on bank and pool questions; untagged = medium. The
   hand-written banks tag the 2 hardest questions per topic (user decision; `check_data.py` wants >= 1 per topic).
   `node_questions` asks for 12 questions, at least 5 hard; the blind verifier never sees the tag. Role packs keep it.
2. **Streak** = the goal's newest submitted diagnostics that ended `skipped`, in a row (partial/open breaks it; gate
   tests, "Start learning" and refreshers don't count). >= 3 (`HARD_STREAK`) -> the next diagnostic is hard; a hard
   diagnostic that is skipped too keeps it hard.
3. **Hard first, not hard only:** banks have 2 hard questions per topic, so a 6-8 question diagnostic takes every hard
   question first (per subtopic, round-robin) and tops up with the rest. Thresholds are unchanged.
4. Logged once per topic as a `decisions` row kind `hard_pool` (agent `assessment`, source `rule`), shown in the Why
   drawer; its rationale says when a topic has no hard questions (usual mix). No migration.
5. Not built: the reopen-as-review-lesson rule already exists (M8a.7); a pool without hard questions is not rebuilt.

## M10b: role-pack quality (2026-12-11)
1. **Ready topics only:** a pack topic's bank is served when it has >= `MIN_POOL` (6) questions covering every
   subtopic (`role_packs.ready_questions`); otherwise live generates and mock uses placeholders.
2. **Versions:** `version` in `template.json`. `--refresh NAME` moves it to `history/template.v<N>.json`; the next live
   build for the role designs v<N+1> under the same name. The bank is kept (questions are by topic key), sources are
   replaced; existing roadmaps keep their stored curriculum.
3. **Pre-warm (user decision: app level, capped):** a live build that creates a pack queues `prewarm_pack`
   (`goal_id` None, key `prewarm_pack:<name>:v<N>:<level>`) after the learner's first-topic jobs; it fills every
   topic's pool in roadmap order. Calls with no goal never count in `GOAL_DAILY_LLM_CALLS`; `PACK_PREWARM_DAILY`
   (40) caps them per UTC day (then the job stops as `paused`). Provider daily caps still apply. Never in mock.
4. **The creating learner shares the pack's scope:** `scope_for` uses the goal's `learned:<name>` cluster even when
   the curriculum's source is the provider, so their pools fill the pack instead of being generated twice.
5. **Promote (user decision: url + title + 300-char excerpt):** `--promote NAME [--force]` refuses incomplete packs,
   writes `role_templates/`, `node_banks/`, `web_samples/` (default_weeks = smallest fit at 10 h/week, aliases =
   role + pack aliases) and runs `check_data.py`; skill mapping is left to a human. Sample sources may be any https url.
6. **Backfill:** `--backfill [--dry-run]` links `custom` AI roadmaps to their role's pack (matched on the learner's
   parsed role) or creates one from the curriculum plus its stored verified pools.

## Auth: email + password (2026-12-11, user decision; replaces name-only login)
1. **No new dependency:** `hashlib.scrypt` (n=2^14, r=8, p=1, 16-byte salt; params stored in the hash), constant-time
   compare; an unknown email does the same work as a wrong password and gets the same 401 text.
2. **Server-side sessions** (`sessions`, Alembic `0013`): random 32-byte token, only its sha256 stored, 30 days
   (`SESSION_DAYS`), deleted on logout; expired rows of a user are cleaned at their next sign-in. Browsers get an
   HttpOnly, SameSite=Lax cookie (`Secure` with `COOKIE_SECURE`, on by default in production); `Authorization: Bearer`
   works for scripts and tests (`?token=1` on register/login returns the token; the frontend never asks for it).
   No JWT: a revocable row is simpler and the app has one server.
3. `X-User-Id` and `POST /login {name}` are gone. `users.name` stays (unique) and is the email for new accounts;
   `display_name` is what screens and certificates show. Old name-only rows keep their goals and can be claimed with
   `scripts/claim_user.py`.
4. **Throttle:** 10 failed sign-ins per email + client address in 15 minutes -> 429 (in memory; one worker).
5. **Admin:** `ADMIN_EMAILS`; the whole-app AI usage (`/usage?scope=all`) is admin-only (403), the toggle is hidden.
6. CSRF: cookies are SameSite=Lax and every write is a JSON POST (preflighted cross-origin), so no token is needed.

## Production readiness (2026-12-11, user decision: security basics, Docker deploy, Postgres support)
1. **One container, one origin:** the image builds the frontend and the API serves it (`SERVE_FRONTEND`); `/api/x`
   = `/x`, other GETs get the SPA (index.html fallback), so `/verify/<id>` is the page and `/api/verify/<id>` the
   JSON. No CORS by default (`ALLOWED_ORIGINS` only for a frontend elsewhere).
2. **One uvicorn worker** stays a rule: jobs and the sign-in throttle are in-process. `--proxy-headers` with
   `FORWARDED_ALLOW_IPS` for the TLS proxy.
3. **Headers:** nosniff, frame DENY, Referrer-Policy, Permissions-Policy, a CSP (self + Google Fonts), HSTS when
   cookies are secure, `no-store` on JSON/PDF. Unhandled errors -> JSON 500 with a fixed text. `/docs` and the OpenAPI
   schema are off in production. `/health` runs `SELECT 1`.
4. **Startup checks** in production only log (`setup: ...`): live without keys, insecure cookies, no
   `PUBLIC_BASE_URL`, no admins. They don't stop the app.
5. **Postgres:** `psycopg[binary]` (the only new dependency), `pool_pre_ping`. SQLite stays the default and the test
   database; `TEST_DATABASE_URL` runs the HTTP tests and a migration round-trip on Postgres.
6. **Pinned** `backend/requirements.txt`; pytest moved to `requirements-dev.txt`. `LLM_TRACE=0` in the image (prompts
   can carry learners' goal text). `seed_demo.py` refuses to run in production.
7. **Verified on Postgres 16** (2026-12-12): the full backend suite with `TEST_DATABASE_URL` (713 passed) and the
   migration round-trip. Two fixes came from it: `0001` creates parent tables first and adds the
   `path_items.branch_id` key after `branches` on Postgres (SQLite schema unchanged), and the usage page's
   "table missing" check runs in a savepoint (a failed statement aborts a Postgres transaction). The Docker image was
   built and run (healthy, non-root, sign-up, background roadmap build).
