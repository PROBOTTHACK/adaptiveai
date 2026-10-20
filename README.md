# AdaptiveAI Lite

Adaptive learning MVP. A learner picks a goal (a cluster of concepts) and a deadline, takes a one-question-per-concept
diagnostic and gets a path of modules. Each module ends with a 5-question test. Failing a test because of a weak
prerequisite opens a remediation **branch**; passing it **merges** back to the same module. Mastering a cluster issues a
certificate with a public verification page.

Grading, branching, merging, pacing and certificates are deterministic Python (`backend/app/engine/`). Questions are
hand-written (`backend/app/data/question_bank.json`). An LLM is used for **one** thing: writing lesson text, and the app works
fully without it (template lessons). Spec: `docs/SPEC.md`. Milestones: `docs/TASKS.md`.

## Requirements
Python 3.10+ and Node 20+ with npm (developed on Python 3.13 and Node 20.19). No Docker, database server or API key required.

## Setup
Windows (PowerShell), from the repo root:
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt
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

Tests always run in mock mode on in-memory SQLite: they never touch your database or call an LLM provider.
`test_all.py` stops at the first failing step and exits non-zero.

## Configuration (`.env` at the repo root)
| Variable | Default | Meaning |
|---|---|---|
| `LLM_MODE` | `mock` | `mock` = template lessons, no network. `live` = try the providers below. Read at API start: restart after changing. |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `MISTRAL_API_KEY` | empty | Any subset. Providers without a key are skipped. |
| `YOUTUBE_API_KEY` | empty | Optional. Empty = the lesson carousel shows the hand-picked videos in `backend/app/data/videos.json`. Set = top YouTube search results per concept (Data API v3 `search.list`, 100 of the free 10,000 daily quota units per search), cached for 7 days; on any API error the cache or the curated list is shown. |
| `DATABASE_URL` | `sqlite:///./adaptiveai.db` | Relative to the API's working directory (`backend/`). |
| `PUBLIC_BASE_URL` | empty | Optional origin where the frontend is served, e.g. `https://learn.example.org`. Certificates then show an absolute `…/verify/<id>` link. Empty = relative link in the PDF; the app uses the browser's origin (fine locally). |

Write values without quotes (quotes become part of the value); text after `#` is a comment; variables already set in your
shell take precedence. `.env` is git-ignored: never commit it, and never paste keys into issues or logs.

### Live lessons (optional)
Providers are tried in the order of `backend/providers.yaml` (all OpenAI-compatible chat-completions endpoints):

| Provider | Key | Model | Free tier (check the provider's console; limits change) |
|---|---|---|---|
| Groq | `GROQ_API_KEY` | `llama-3.3-70b-versatile` | Yes, no card; per-minute and per-day limits |
| Gemini | `GEMINI_API_KEY` | `gemini-3.8-flash` | Yes, with per-day limits |
| OpenRouter | `OPENROUTER_API_KEY` | `meta-llama/llama-3.3-70b-instruct:free` | ~50 requests/day; free variants may disappear |
| Mistral | `MISTRAL_API_KEY` | `mistral-small-latest` | Limited free tier |

Model IDs were checked against the official docs on 2026-10-16 without live calls; verify again before relying on them.
The easiest setup is Groq: create a key at console.groq.com, then set `LLM_MODE=live` and `GROQ_API_KEY=...` in `.env`
and restart the API. Check the configuration without any network call:
```powershell
cd backend; ..\.venv\Scripts\python -c "from app import config, llm, os; print('mode', config.LLM_MODE); [print(p['name'], p['model'], 'key set' if os.getenv(p['key_env']) else 'no key') for p in llm.load_providers()]"
```
Behaviour: 429/5xx/timeout/network error -> that provider cools down for 60s and the next is tried; invalid JSON -> one repair
request, then the next provider; everything failed or the 90s budget used up -> template lesson. Only real LLM lessons are
cached (per concept), so each concept is generated once. Only the concept name is sent; no personal data.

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
- Name-only login by design: the `X-User-Id` header is trusted, so anyone can act as any user id. Not for real deployments.
- Live lesson generation is synchronous: the first open of a concept can take up to ~90s ("Still generating your lesson…"
  appears after 4s; the browser gives up after 120s and offers a retry). Mock mode and cached lessons are instant.
- In-progress assessment answers survive a page refresh in the same tab (`sessionStorage`), not a new tab or browser.
  Confirming "Leave" discards the draft. After a submit whose result couldn't be confirmed (timeout, network, 5xx) the draft
  is kept, even if you open the dashboard, so a refresh reopens the assessment and "Check again" finds out what happened.
- Fonts load from Google Fonts; with the CDN blocked the app falls back to system fonts.
- FastAPI does not serve the built frontend; for a deployment, serve `frontend/dist` and proxy `/api` to the API yourself.
- Browser behaviour (layout, keyboard, reduced motion) is verified manually, not by automated tests.
