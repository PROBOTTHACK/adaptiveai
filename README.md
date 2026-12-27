# AdaptiveAI

Adaptive learning MVP. A learner picks a goal (a cluster of concepts) and a deadline, takes a one-question-per-concept
diagnostic and gets a path of modules. Each module ends with a 5-question test. Failing a test because of a weak
prerequisite opens a remediation **branch**; passing it **merges** back to the same module. Mastering a cluster issues a
certificate with a public verification page.

Tracks cover web development on the MERN stack: Frontend, JavaScript, React, Node & Express, MongoDB & Mongoose, and
MERN Full Stack.

**Roadmap goals (new).** A learner can also describe a goal in their own words ("I want to be an AI Engineer in 3
months"). The Curriculum Architect turns it into a weekly roadmap of topics sized to their weekly hours, and says
honestly when the goal doesn't fit the time. For now a roadmap is a plan to read: lessons and tests on its topics
arrive in a later milestone (FULL_SPEC M6), while the MERN tracks keep the full learn/test/branch/certificate flow.

Grading, branching, merging, pacing and certificates are deterministic Python (`backend/app/engine/`). In live mode an LLM
writes lesson text, **proposes** a personalised path order (from the learner's profile and diagnostic), **proposes** which
prerequisites a refresher reviews, and writes question pools per concept and level. Python validates every proposal and
falls back to its fixed rules; the LLM never grades. The app works fully without an LLM (template lessons, hand-written
questions in `backend/app/data/question_bank.json`, standard path). Spec: `docs/SPEC.md`. Milestones: `docs/TASKS.md`.

## Requirements
Python 3.10+ and Node 20+ with npm (developed on Python 3.13 and Node 20.19). No Docker, database server or API key required
for development; for a server see [Deploy](#deploy).

## Setup
Windows (PowerShell), from the repo root:
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
cd frontend; npm install; cd ..
Copy-Item .env.example .env        # optional; mock mode is the default without it
```
macOS / Linux: the same with `.venv/bin/python` and `cp .env.example .env`.

## Run
Two terminals, from the repo root:
```powershell
cd backend; ..\.venv\Scripts\python -m uvicorn app.main:app --workers 1     # API on http://localhost:8000
cd frontend; npm run dev                                                      # app on http://localhost:5173
```
With GNU Make: `make api` and `make web`. The Vite dev server proxies `/api/*` to the API (prefix stripped), so no CORS setup.

## Test
| What | Windows (no Make) | With Make |
|---|---|---|
| Everything: backend tests, data check, frontend tests, production build | `.venv\Scripts\python scripts\test_all.py` | `make verify` |
| Backend + frontend unit tests | `.venv\Scripts\python scripts\test_all.py --quick` | `make test` |
| Backend tests only | `cd backend; ..\.venv\Scripts\python -m pytest -q` | |
| Frontend tests only | `cd frontend; npm test` | |
| Data files | `.venv\Scripts\python scripts\check_data.py` | `make check` |
| Live provider smoke test (opt-in, uses your `.env` keys, ~1 request per provider with a key) | `cd backend; ..\.venv\Scripts\python -m pytest -m live -q -s` | |

Tests always run in mock mode on in-memory SQLite: they never touch your database or call an LLM provider (real
provider keys from `.env` are removed for every test, even the ones that switch to live mode with a faked LLM).
`test_all.py` stops at the first failing step and exits non-zero. Tests marked `live` are the only ones that keep
the keys; they are deselected unless you pass `-m live`.

## Configuration (`.env` at the repo root)
| Variable | Default | Meaning |
|---|---|---|
| `LLM_MODE` | `mock` | `mock` = template lessons, standard path, hand-written questions, no network. `live` = use the providers below for lessons, path/refresher proposals and question pools. Read at API start: restart after changing. |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `MISTRAL_API_KEY` | empty | Any subset. Providers without a key are skipped. |
| `DATABASE_URL` | `sqlite:///./adaptiveai.db` | Relative to the API's working directory (`backend/`). |
| `SEARCH_API_KEY` | empty | Tavily API key for web grounding of roadmaps (live mode). Empty = sample sources. |
| `SEARCH_PROVIDER` | tavily | `sample` forces the bundled sample sources even with a key. |
| `GOAL_DAILY_LLM_CALLS` | 60 | Real LLM calls allowed per goal per UTC day; above it the deterministic fallback is used. |
| `PUBLIC_BASE_URL` | empty | Optional origin where the frontend is served, e.g. `https://learn.example.org`. Certificates then show an absolute `…/verify/<id>` link. Empty = relative link in the PDF; the app uses the browser's origin (fine locally). |

Write values without quotes (quotes become part of the value); text after `#` is a comment; variables already set in your
shell take precedence. `.env` is git-ignored: never commit it, and never paste keys into issues or logs.

### Live lessons (optional)
Providers are tried in the order of `backend/providers.yaml` (all OpenAI-compatible chat-completions endpoints):

| Provider | Key | Model (then fallback models) | Gap between requests |
|---|---|---|---|
| Groq | `GROQ_API_KEY` | `openai/gpt-oss-120b` (`qwen/qwen3.8-27b`, `openai/gpt-oss-20b`, `llama-3.1-8b-instant`) | 2.4s |
| Gemini | `GEMINI_API_KEY` | `gemini-3.7-flash` (`gemini-2.5-flash`, `gemini-2.5-flash-lite`) | 4.0s |
| OpenRouter | `OPENROUTER_API_KEY` | `qwen/qwen3.8-27b:free` (`openai/gpt-oss-120b:free`, `openai/gpt-oss-20b:free`, `meta-llama/llama-3.3-70b-instruct:free`) | 4.0s |
| Mistral | `MISTRAL_API_KEY` | `mistral-small-latest` (`open-mistral-nemo`, `ministral-8b-latest`, `ministral-3b-latest`) | 1.1s |

Each provider tries its model, then its fallback models, before moving to the next provider; each model has its own
cooldown. Free tiers and model IDs change: check the provider's console if an entry keeps failing.
The easiest setup is Groq: create a key at console.groq.com, then set `LLM_MODE=live` and `GROQ_API_KEY=...` in `.env`
and restart the API. Check the configuration without any network call:
```powershell
cd backend; ..\.venv\Scripts\python -c "from app import config, llm, os; print('mode', config.LLM_MODE); [print(p['name'], p['model'], 'key set' if os.getenv(p['key_env']) else 'no key') for p in llm.load_providers()]"
```
Behaviour: 429/5xx/timeout/network error -> that model cools down for 60s and the next model/provider is tried; invalid JSON
-> one repair request, then the next model/provider; everything failed or the 90s budget used up -> template lesson. Only real LLM lessons are
cached (per concept), so each concept is generated once.

Personalisation in live mode (all optional, all with a fallback):
- **Path**: when the diagnostic is submitted, the planner orders the remaining concepts for the learner and may leave out
  prerequisites the profile says they know (45s budget). The server always keeps the goal's own concepts and puts
  prerequisites first. The route view shows "Personalised by AI" with the reason, or "Standard path".
- **Refresher**: after a failed test the planner may choose up to 3 unpassed prerequisites to review (12s budget, so the
  submit stays under the browser's 20s limit). Nothing valid -> the standard gap rule.
- **Questions**: opening a module generates a pool of 10 questions for that concept at the goal's level in the background
  (cached per concept + level). Tests and the diagnostic use a cached pool when there is one, else the hand-written bank;
  they never wait for the LLM.

Sent to providers: concept names, scores, the text of wrongly answered questions, and the optional profile (level,
background, what you want to build). Never your name or user id.

### LLM routing and the call log
Every LLM call goes through `backend/app/llm/router.py`: `generate(task, messages, schema)` returns an
`AgentResult(data, source, rationale)`. Task profiles live in `backend/llm_tasks.yaml` (model IDs stay in
`providers.yaml`): which providers a task prefers (the others follow as fallback), its time budget and temperature, plus a
global cap on concurrent calls (`max_concurrency`). Current tasks: `lesson`, `path_plan`, `path_review`,
`question_generate` (same order and budgets as before) and `question_verify` (never answered by the provider that wrote
the question; used from M6). If no provider returns valid JSON in time, the feature uses its deterministic fallback.
With `LLM_MODE=mock` the router serves `backend/tests/fixtures/llm/<task>.json` (the Lite features keep their own mock
behaviour: template lesson, standard path, hand-written bank).

Each call adds a row to `agent_runs` (task, agent, provider, model, tokens, latency, ok, fallback used, a short error
code, never a provider's message). Look at it with any SQLite client, e.g. from `backend/`:
```powershell
..\.venv\Scripts\python -c "import sqlite3; [print(r) for r in sqlite3.connect('adaptiveai.db').execute('select task, provider, model, ok, error, latency_ms from agent_runs order by id desc limit 20')]"
```

### Database migrations
The schema is managed by Alembic (`backend/migrations/`). The API upgrades the database to the newest revision when it
starts, and so does `scripts/seed_demo.py`. A database from L5 (built before migrations existed) is upgraded in place: its
data is kept, and each existing goal gets its concept graph from the MERN template on first use. A database from before L5
is not supported: delete it (by default `backend\adaptiveai.db`). Manual commands, from `backend/`:
```powershell
..\.venv\Scripts\python -m alembic upgrade head        # uses DATABASE_URL from .env
..\.venv\Scripts\python -m alembic current
```
Every goal stores its own concept graph (`curricula`, `nodes`, `node_edges`, `subtopics`); the engine reads it through
`engine/graph_store.GraphView`. MERN goals get it from the `mern` role template (`app/role_templates.py`). Plan:
`docs/FULL_SPEC.md`; decisions it does not cover: `docs/DECISIONS.md`.

### Roadmap goals (Curriculum Architect)
`POST /goals` takes either `cluster_id` (a MERN track, as before) or `goal_text` (+ `weekly_hours`, optional
`deadline` and `profile`). `GET /goals/{id}/curriculum` returns the roadmap: role, source, warnings, topics with hours,
priority (`must_have` = core, `nice_to_have` = optional), `kind` (`topic` | `project`), subtopics and weeks.
- **Mock mode** (default): the goal text is matched to one of four role templates in `backend/app/data/role_templates/`
  (AI Engineer, Data Analyst, Backend Developer, Full-stack Developer (MERN)). Any other role gets a clear message
  listing these.
- **Live mode**: the `goal_parse` and `skill_synthesis` router tasks propose the role and the topics (from model
  knowledge; web research comes later). If the proposal is invalid or no provider answers, the template is used.
- **Validation** (`engine/curriculum.py`, always): unique keys, known prerequisites, cycles repaired, at most
  0.85 x weeks x hours of core topics (hours scaled down to 60%, then core topics made optional, then optional topics
  left out), week-by-week schedule, a capstone project at the end, and an honest warning whenever something was cut.
- Time frame: the deadline field wins; otherwise a duration in the text ("in 3 months" = 13 weeks); otherwise 12 weeks.
- **Background build (M4).** `POST /goals` with `goal_text` only runs the fast checks (past deadline, unknown role in
  mock mode → 422), then answers `{goal, job}` at once; the roadmap is built by a background job (`jobs` table, run by
  `agents/orchestrator.py` on FastAPI BackgroundTasks). The roadmap page polls `GET /jobs/{id}` every 2 s and shows the
  stages (reading → designing → checking → scheduling). While building or after a failure, `GET /goals/{id}/curriculum`
  returns `{goal, status, job}`; a failed build shows the reason and "Try again" (`POST /goals/{id}/curriculum/rebuild`).
- **Web grounding (M5).** Before designing, the build researches the role (`services/web.py`): in live mode with
  `SEARCH_API_KEY` set, a [Tavily](https://tavily.com) search for "<role> roadmap skills" and "<role> job description
  requirements" (role name only; job boards and social sites are skipped; results cached 7 days in `web_cache`).
  Without a key, in mock mode and in tests, each role template's hand-written **sample sources**
  (`backend/app/data/web_samples/`) are used and labelled "Sample sources". Skill mentions are counted with the skill
  dictionary `backend/app/data/skill_aliases.json`, so each topic shows real counts ("In 4 of 6 sources") and the
  roadmap lists its sources. The LLM only sees those counts, never page text.
- **Playing a roadmap (M6).** Topics whose prerequisites are done are *ready*: **Test out** (a 6-8 question
  diagnostic over every subtopic: >= 75% with no subtopic under 40% skips the topic; >= 50% keeps only the weak
  subtopics; otherwise the topic opens) or **Start learning**. An open topic has daily lessons (M7, below) and the
  **topic test**: 5 questions, weak subtopics first, plus one uncounted review question from an earlier
  topic; 70% passes and unlocks the topics that depend on it. Projects are marked done. Endpoints: `GET /nodes/{id}`,
  `POST /nodes/{id}/diagnostic/start|submit`, `/gate/start|submit`, `/learn`, `/complete`.
- **Questions:** mock mode uses hand-written banks for the MERN and AI Engineer roadmaps
  (`backend/app/data/node_banks/`); Data Analyst and Backend need live mode. In live mode the Assessment Agent writes
  questions per topic (`node_questions`), a second provider answers them blind (`node_verify`), and only matching
  questions are kept (>= 6, every subtopic covered). Pools are built in background jobs when a topic becomes ready;
  a test that starts before its pool exists shows "Preparing your questions…".
- **Lessons (M7).** An open topic is split into daily lessons (DeepDive Agent, router task `node_syllabus`): every
  subtopic gets a lesson, plus practice and a mini-project every ~5 lessons; minutes fit your daily time (weekly
  hours / 5) and the topic's estimate; at most 12. A partial topic lists only its weak subtopics' lessons. The
  **topic test opens once 80% of the listed lessons are completed**. Mock mode (and any failure) uses that heuristic.
  Each lesson (Content Agent, router task `lesson_compose`) is written in live mode from up to 4 web pages found with
  Tavily (`SEARCH_API_KEY`), each trimmed to ~2,500 words, and lists its **sources** with what each contributed.
  Safeguards: pages are passed in `<source>` blocks the prompt declares as data to ignore instructions in, the model
  has no tools, the output is schema-checked and may only cite the pages it was given; page text is never stored.
  No pages -> written from model knowledge; LLM failure or mock mode -> an outline from the lesson's goals; both are
  marked **"Not grounded in sources"**. Code samples are never run ("Unverified"). Each lesson links a YouTube search
  (no API). Live lessons are built in background jobs (`build_syllabus`, `build_lesson`) and the next lesson is
  prefetched. Endpoints: `GET /nodes/{id}/syllabus`, `GET /nodes/{id}/lessons/{key}`,
  `POST /nodes/{id}/lessons/{key}/complete`.
- **Remedial branches (M8a, Path Controller).** A failed topic test goes through a fixed decision table: the
  uncounted review question comes from a direct prerequisite when possible, and missing it opens a **branch** on that
  prerequisite; failing the same subtopic twice in a row opens a branch on those subtopics; a first failure re-lists
  the weak subtopics' lessons; a near miss (60-70%, nothing weak) is a plain retry. A branch **pauses** the topic
  behind refreshers (a <= 20-minute mini-lesson + a 3-4 question test, 70% passes). Two topics failing on the same
  concept **share** one refresher, and passing it merges both back. Refreshers covered another way are **pruned**. A
  topic skipped by diagnostic whose review question is missed comes back as a **quick review** (nothing is paused).
  In live mode the AI (router task `root_cause`) may pick the root causes among the prerequisites and weak subtopics or
  propose up to 2 new micro-concepts (with their own generated questions); Python validates the proposal and falls
  back to the table's items. Every decision is stored in `decisions`. Endpoints: `GET /remedial/{id}`,
  `POST /remedial/{id}/lesson/complete`, `POST /remedial/{id}/test/start|submit`.
- **One product for every goal (M8c).** A roadmap the AI builds works exactly like a MERN track and uses the same
  screens: dashboard (up next, pace, Monitor + re-plan), knowledge map and route with detours, credentials, goal cards
  with a mini-map. Each topic has a diagnostic (test out), lessons, a gate test; a failed gate lets the Path
  Controller open refreshers (the topic pauses on the map and merges back); finishing every core topic issues a
  verifiable certificate (PDF + `/verify`). `GET /goals/{id}/path` serves both kinds with the goal's own `graph`.
  The weekly schedule, sources and reviews stay on the roadmap page ("Weekly schedule" on the dashboard).
- **Role packs: designed once, reused.** Hand-written data comes first (`backend/app/data/`). For any other role the
  AI designs the roadmap once (live: `skill_synthesis`, Groq first, 150 s budget, at most 50 s per request); after
  Python validates it, it is saved as a role pack in the same formats, `backend/learned/<role>/` (gitignored):
  `template.json` (topics), `bank.json` (questions; every verified pool a live job writes is appended) and
  `sources.json`. The next goal for that role ("Data Science" = "Data Scientist") is built from the pack with no AI
  design call, in mock mode too, and fitted to that learner's time. Only role-level content is saved: never goal text,
  profile or names. `.venv\Scripts\python scripts\role_packs.py --list` / `--delete <name>`; promote a good pack by
  copying its files into `backend/app/data/`. If the AI cannot plan, the build fails with the reason and Try again.
- **Mock mode without questions:** a topic with no hand-written, pack or generated questions uses placeholder questions
  (about what the topic covers, labelled "Practice questions (mock mode)") so the whole loop still runs offline; live
  mode writes real ones (checked blind by a second provider).
- **LLM trace (debugging).** Every provider request is appended to `backend/logs/llm_trace.jsonl` (gitignored;
  `LLM_TRACE=0` turns it off): task, goal, job, provider/model, first try or repair, the system and user prompt, the
  raw response, outcome (`ok`, `invalid`, `timeout`, `http_429`, `budget`...), latency and tokens; plus each build stage.
  No keys or headers. Read it with `.venv\Scripts\python scripts\llm_trace.py --goal 6 --failed` (`--full` prints
  prompts and responses, `--task skill_synthesis`, `--last 100`). Failed calls also keep their `agent_runs` row now.
- **Learner Monitor + re-plan (M8b).** The roadmap shows your pace (hours of finished topics and completed lessons vs
  the hours the schedule expected by today: ahead >= 1.15, on track >= 0.85, else behind), how many of the last 7 days
  you were active, the hardest topics (a struggle score from test scores, retries, time over the estimate and
  refreshers) and a short coaching note (live: router task `coach_note`, once a day; mock: a template). After **7 days
  behind** a **"Re-plan available"** card proposes a roadmap v2: optional topics nothing depends on are dropped (least
  evidence first) and the rest is rescheduled from this week; core topics and your progress are kept. Nothing changes
  until you accept ("Not now" hides it for 7 days). Live mode may ask the LLM for the order (`replan_order`); Python
  validates it. Endpoints: `GET /goals/{id}/monitor`, `POST /goals/{id}/replan/accept|dismiss`. Demo:
  `.venv\Scripts\python scripts\seed_demo.py --behind`, log in as `demo`, open the MERN roadmap.
- A restart of the API marks unfinished builds failed ("interrupted"), so they can be retried. One worker only.
- **Daily LLM ceiling:** at most `GOAL_DAILY_LLM_CALLS` (default 60) real LLM calls per goal per UTC day; past it the
  template/fallback is used and the call is logged in `agent_runs` with error `goal_budget`.
- **"Why?"** on a topic, a refresher, a paused topic or the re-plan card opens a side panel: what was decided, the fixed
  rule, the reason, and whether a rule or the AI decided (`GET /goals/{id}/decisions?node=`).
- **"Ask AdaptiveAI"** (on a roadmap): type a request ("I already know SQL", "I only have 5 hours a week now", "why am
  I on this detour?", "redo my plan"). It proposes ONE action from a fixed list; nothing happens until you press its
  button. Live: router task `intent_route`; mock: keyword rules.

### AI usage, daily limits and the provider check
- **AI usage** (sidebar): every request sent to a model (`llm_requests`, also retries and models that failed before a
  fallback answered), by model, by provider and in total, with HTTP outcomes (401 bad key, 404 unknown model, 429
  limit), latency and tokens. "Whole app" or "My goals"; 7 or 30 days. Same numbers in the terminal:
  `.venv\Scripts\python scripts\llm_trace.py --stats`.
- **Daily limits:** a model whose free daily quota is used up is skipped until it resets: `daily_caps` per model in
  `backend/providers.yaml` (Groq: 1,000/day), or any 429 that names a daily quota. `reset_utc_offset` = the provider's
  midnight (Groq UTC, Gemini Pacific). Shown in the "Daily limits" card.
- **Provider check:** `.venv\Scripts\python scripts\check_providers.py` lists which configured models exist and sends one
  tiny JSON request to each (`--provider groq`, `--no-probe`, `--free` for OpenRouter's free JSON models). Run it when a
  model starts failing, then update `providers.yaml`.

## Deploy

### Vercel + Render + Neon

Create a Neon project near the Render backend's region. In the Render web service's Environment settings,
set `DATABASE_URL` to the direct Neon connection string with the `postgresql+psycopg://` prefix and
`sslmode=require`. Run one Uvicorn worker. The API applies migrations on startup. Keep local development
on SQLite in the repo-root `.env` unless you intentionally use a separate Neon development database.
Existing SQLite data is not copied to Neon automatically. Generated role packs also require persistent
file storage on Render if you need them to survive redeployments.

### Docker

One container serves the API and the built frontend (`Dockerfile`, `docker-compose.yml`). On the server:
```sh
cp .env.example .env    # then set at least: APP_ENV=production, PUBLIC_BASE_URL, ADMIN_EMAILS, LLM_MODE + keys
docker compose up -d --build            # http://<server>:8000, data (SQLite, role packs) in the "appdata" volume
docker compose logs -f app              # "setup:" lines name risky settings
```
- **HTTPS is required** for sign-in in production (session cookies are `Secure`). Put a TLS proxy in front, e.g. Caddy:
  `learn.example.com { reverse_proxy localhost:8000 }`, and set `FORWARDED_ALLOW_IPS` to the proxy's address.
- **Test on Postgres:** `docker run -d --name aai-pg -e POSTGRES_PASSWORD=test -e POSTGRES_USER=test -e POSTGRES_DB=test -p 55432:5432 postgres:16-alpine`,
  then from `backend/`: `TEST_DATABASE_URL=postgresql+psycopg://test:test@127.0.0.1:55432/test pytest -q` (HTTP tests +
  a migration round-trip run on it; ~4 min).
- **Postgres** (optional): set `POSTGRES_PASSWORD` and `DATABASE_URL_DOCKER=postgresql+psycopg://adaptiveai:<password>@postgres:5432/adaptiveai`
  in `.env`, then `docker compose --profile postgres up -d --build`. Migrations run at start for both databases.
- **Neon (hosted Postgres):** set `DATABASE_URL_DOCKER` (or `DATABASE_URL` without Docker) to Neon's **direct**
  connection string (not the `-pooler` host; the app keeps its own small pool), written as
  `postgresql+psycopg://USER:PASS@ep-xxx.REGION.aws.neon.tech/DB?sslmode=require`. The first start creates every table.
  Data from a local SQLite database is not copied over. Keep a persistent volume for `/data` anyway: role packs
  (`LEARNED_DIR`) are files, not database rows. A suspended Neon database adds about 1 s to the first request.
- **Any goal needs live mode:** `LLM_MODE=live` + `GROQ_API_KEY` + `GEMINI_API_KEY` (+ `SEARCH_API_KEY` for real
  sources). Mock mode only builds roles that have a template. Free-tier LLM quotas (Groq ~1,000 requests/day per model,
  `GOAL_DAILY_LLM_CALLS` per goal) are the real capacity limit, not the database.
- **One worker only:** background jobs (roadmap builds, questions, lessons) and the sign-in throttle run inside the API
  process. Scale up the machine, not the worker count.
- **Backups:** SQLite: copy `/data/adaptiveai.db` from the volume while the app is stopped (or `sqlite3 .backup`);
  Postgres: `docker compose exec postgres pg_dump -U adaptiveai adaptiveai > backup.sql`. Back up `/data/learned`
  (role packs) too.
- **Admins:** the emails in `ADMIN_EMAILS` see the whole app's AI usage. Sign up with one of them.
- `LLM_TRACE` is off in the image (prompts can contain learners' goal text); turn it on only to debug.
- Health: `GET /health` (also used by the container healthcheck). API docs (`/docs`) are off in production.

## Demo script (acceptance A-E, mock mode)
To keep your normal database untouched, use a separate demo database in **both** terminals before starting:
`$env:DATABASE_URL = "sqlite:///./demo.db"` (PowerShell) or `export DATABASE_URL=sqlite:///./demo.db`.

1. **A - diagnostic skips known concepts.** Log in with any name, choose *React Mastery*, answer some diagnostic questions
   correctly. Those concepts show as mastered on the knowledge map and are not in the path.
2. **B - prerequisite gap creates a branch.** `.venv\Scripts\python scripts\seed_demo.py`, log in as `demo`. Pass *React
   Components & Props* and *State & Effects*, then in *Data Fetching in React* answer the **Fetch API** questions wrong and
   the rest right. The result says a refresher was created; the dashboard shows "Gap found in Fetch API", the parent module is
   *paused* and the refresher lane sits under it.
3. **C - merge returns to the same module.** Pass the Fetch API refresher. The branch resolves and *Data Fetching in React*
   (the same item) is in progress again; retake its test.
4. **D - certificate.** Pass it. *React Mastery* is certified; open the PDF and the verify link: `/verify/<id>` says valid.
5. **E - no keys needed.** All of the above runs with `LLM_MODE=mock` (lessons are marked *Template lesson*). Optionally repeat
   a lesson with `LLM_MODE=live` and a key: it is marked *Generated · groq*.

## Known limitations
- Accounts are email + password (no password-reset email yet). An old name-only account signs in again after
  `scripts/claim_user.py --name <old name> --email <email>`. `scripts/seed_demo.py` makes `demo@example.com` /
  `demo-password` (development only).
- Live lesson generation is synchronous: the first open of a concept can take up to ~90s ("Still generating your lesson…"
  appears after 4s; the browser gives up after 120s and offers a retry). Mock mode and cached lessons are instant.
- In-progress assessment answers survive a page refresh in the same tab (`sessionStorage`), not a new tab or browser.
  Confirming "Leave" discards the draft. After a submit whose result couldn't be confirmed (timeout, network, 5xx) the draft
  is kept, even if you open the dashboard, so a refresh reopens the assessment and "Check again" finds out what happened.
- In live mode, submitting the diagnostic can take up to ~45s while the path is planned ("Building your path…").
- A question pool exists only after its module was opened once in live mode; until then the hand-written bank is used.
- Fonts load from Google Fonts; with the CDN blocked the app falls back to system fonts.
- FastAPI does not serve the built frontend; for a deployment, serve `frontend/dist` and proxy `/api` to the API yourself.
- Browser behaviour (layout, keyboard, reduced motion) is verified manually, not by automated tests.
