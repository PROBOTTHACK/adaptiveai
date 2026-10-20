# AdaptiveAI Lite — Spec (single source of truth)

## 1. Data (already provided, do not regenerate)
- `backend/app/data/webdev_graph.json`: 9 concepts (`id, name, prereqs[], cluster`) and 3 clusters = certificates:
  `frontend`, `javascript`, `react`. Prereq chain example: react_data_fetching <- react_hooks, js_fetch.
- `backend/app/data/question_bank.json`: `{concept_id: [5 questions]}`; each `{id, concept_id, question, options[4], correct_index, explanation}`.
- `scripts/check_data.py` validates both files (acyclic graph, 5 valid questions per concept). Run `make check`.

## 2. User flow
1. **Login by name**: POST /login {name} -> get-or-create user, returns `user_id` (client sends `X-User-Id`). No passwords.
2. **Goal**: choose `cluster_id`, `deadline` (date), `weekly_hours`. Target concepts = cluster concepts + all their transitive prereqs.
3. **Diagnostic**: 1 random question per target concept. Correct -> concept `confidence=1.0` (skipped from path, `mastered=true`);
   wrong -> `confidence=0.0`.
4. **Path**: topological order of non-skipped target concepts, one main PathItem each. First is `available`, rest `locked`.
5. **Module**: lesson for the item's concept (LLM or template, cached) + YouTube *search URL* (`https://www.youtube.com/results?search_query=<name>+tutorial`) + practice task
   + a carousel of recommended videos (opens on YouTube): the curated `data/videos.json` by default, or live YouTube Data API
   search results when `YOUTUBE_API_KEY` is set (cached per concept for 7 days; any failure falls back to cache, then curated).
6. **Test**: 5 questions from the bank (see 3). Submit -> grader -> engine decides next state.
7. **Dashboard** (on the path page): % done, pacing, active branches, certificates.

## 3. Rules (constants in `config.py`)
- Test composition: 3 questions of the item's concept + 1 each from up to 2 of its prereqs (if none, 5 from own concept).
  Avoid questions already used in earlier attempts of this item when possible; shuffle order.
- Grader: `concept_score = correct/asked` per concept. **PASS = overall >= 0.7 AND no concept < 0.5.**
  If the pool runs out (2nd+ retake), previously used questions fill the remaining slots.
- On pass: item `passed`; the item's own concept and any concept with score >= 0.7 get `mastered=true`; unlock next item (see branching).
  (Own concept always: a pass can have own = 2/3 < 0.7, and a passed item is never retaken, so otherwise that concept,
  and the cluster certificate, could never be earned.)
- **Gap** = a *prerequisite* concept of the item with score < 0.5 that has NO passed PathItem for the same goal
  (diagnostic-skipped concepts have none, so they CAN become gaps; this is what makes branches demo-able).
- On fail: if gaps and `depth < 2` -> **branch**: item becomes `paused`; Branch(parent=item, depth=item.depth+1)
  with up to 3 mini-module items (one per gap, `kind="branch"`), the first `available`, the rest `locked`.
  Gap concepts get `mastered=false`. Else (no gaps or depth cap): item stays `in_progress`; learner retakes with new questions.
- **Merge**: when the last item of a branch passes -> Branch `resolved`, parent item back to `in_progress` (SAME item, retake its test).
  A branch item that passes unlocks the next item of its branch only.
- Main-path items have `depth=0`; items inside a branch have the branch's depth. A failed branch item at depth 1 may spawn a depth-2 branch; depth 2 never spawns.
- When a main item passes: next main item (by position) becomes `available`; if none left, goal is `completed`.
- **Certificate**: after any pass, if all concepts of the goal's own cluster (`goal.cluster_id`) are `mastered` and the user
  has no certificate for it yet -> issue one. Prerequisite clusters (e.g. `javascript` in a React goal) are never certified
  by that goal, since their mastery may come only from diagnostic answers. No certificate is issued by the diagnostic alone.
- **Pacing**: `remaining_main_items * 2h` vs `weeks_left * weekly_hours` -> `on_track` or `behind` (`weeks_left = max(days_left,1)/7`).

## 4. Backend layout
```
backend/app/
  main.py config.py db.py models.py schemas.py llm.py
  routers.py                 (single file is fine: all endpoints)
  engine/ graph.py grader.py test_builder.py path_builder.py branching.py pacing.py
  services/ certificate.py   (reportlab PDF + public_id)
  data/ webdev_graph.json question_bank.json
backend/tests/ test_engine_*.py test_api_flow.py test_submit_endpoint.py test_acceptance.py test_llm.py test_certificate.py
scripts/ check_data.py seed_demo.py test_all.py (backend tests + data check + frontend tests + build; no Make needed)
frontend/src/ api.js App.jsx index.css views/ ui/ lib/ (pure logic + `node --test` unit tests, `npm test`)
```
The frontend imports `backend/app/data/webdev_graph.json` at build time (Vite `server.fs.allow`) to draw the knowledge map;
the question bank is never imported by the frontend.
Engine functions take a SQLAlchemy `Session` (tests use in-memory SQLite). Keep them small, typed, with docstrings.

## 5. Models (SQLAlchemy, SQLite, `Base.metadata.create_all`)
User(id, name unique) · Goal(id, user_id, cluster_id, deadline, weekly_hours, status, diagnostic_done) ·
Mastery(id, goal_id, concept_id, confidence, mastered) · PathItem(id, goal_id, concept_id, title, position, kind main|branch,
status locked|available|in_progress|passed|paused, branch_id null, depth) · Branch(id, goal_id, parent_item_id, depth, status active|resolved) ·
ModuleContent(concept_id PK, content JSON, served_by) · TestAttempt(id, item_id, questions JSON incl. answers (server only), responses JSON,
overall, concept_scores JSON, passed, created_at) · Certificate(id, user_id, goal_id, cluster_id, public_id, issued_at).
Diagnostic questions are stored on Goal (`diagnostic` JSON, server-side) so submit can grade them.

## 6. API (JSON; header `X-User-Id`; never expose `correct_index` before submit)
- POST /login {name} · GET /clusters · GET /goals (the user's goals, newest first)
- POST /goals {cluster_id, deadline, weekly_hours} -> goal + diagnostic questions (answers stripped)
- POST /goals/{id}/diagnostic {answers:{question_id:index}} -> confidences + created path
- GET /goals/{id}/path -> items grouped (main + branches with parent), pacing, progress, certificates
- GET /items/{id}/module -> lesson (generated/cached) + videos [{id, title, channel}] + video_source ("curated" | "youtube") + video_url
- POST /items/{id}/test/start -> {attempt_id, questions(no answers)} · POST /items/{id}/test/submit {attempt_id, answers}
  -> {overall, concept_scores, passed, per-question explanations, outcome: advance|branch_created|merged|retry|goal_completed, new_certificates}
- GET /certificates/{public_id}/pdf · GET /verify/{public_id} (public: valid, holder name, cluster, date)
- LLM unavailable never returns raw errors: module endpoint falls back to the template lesson.
- Additive fields (beyond the above, contracts unchanged): goal `diagnostic_done`; path `active_branches`, `mastery`;
  submit `branch_id`, `concept_names`; certificates `verify_url` (see `PUBLIC_BASE_URL`, section 10).
- Submit errors: 404 attempt not found / not this item's · 409 `attempt already submitted` · 409 only the newest attempt of
  an item is submittable (a newer attempt or a branch merge supersedes older ones). A refused submit never changes state.

## 7. LLM (`llm.py`, ~100 lines, ONE task: lesson generation)
- `LLM_MODE=mock` (default; tests force it) returns a template lesson built from the concept name + 3 generic bullets. No network.
- `LLM_MODE=live`: ordered list in `backend/providers.yaml`: `[{name, base_url, key_env, model}]`, all **OpenAI-compatible chat-completions** endpoints (Groq, OpenRouter, Mistral, and Gemini via its
  OpenAI-compatible URL). Verify model IDs against each provider's docs; they change.
- Algorithm: for each entry with a key set and not in cooldown: sleep to keep >=2s between requests; call with `response_format=json_object`,
  timeout 60s; on 429/5xx/timeout -> 60s cooldown, next entry; parse JSON tolerantly (strip fences) -> validate with Pydantic
  `Lesson`; on invalid retry once with the error appended, then next entry. All fail -> template lesson. Cache result in ModuleContent with `served_by`.
  Only real LLM-generated lessons are cached; mock/template lessons are not, so a later live run can replace them.
- Lesson schema: `{title, summary (150-250 words), key_points[3-5], snippets[{language,title,code,explanation}] (1-2), practice{title,description,steps[]}}`.
  The prompt targets 150-250 words; validation intentionally accepts 100-350 so a slightly off-length lesson is not discarded.
- Known limitation: live provider calls run synchronously inside the module request. Total generation time per lesson is
  capped at `LESSON_BUDGET_S = 90` (no new provider call or repair starts after it; each call's timeout is
  min(60s, remaining budget)); when exhausted -> template lesson. Mock mode is unaffected; optional `prewarm.py` avoids it.
- The HTTP client a call creates is always closed (also on errors).
- Providers (model IDs checked 2026-10-16 against official docs only; no live calls):
  | name | key env | model | note |
  |---|---|---|---|
  | groq | GROQ_API_KEY | llama-3.3-70b-versatile | listed as a production model |
  | gemini | GEMINI_API_KEY | gemini-3.8-flash | id used in Google's OpenAI-compatibility docs; 2.5 models are limited to prior users. `json_object` mode is not documented there: if refused, the entry fails over. |
  | openrouter | OPENROUTER_API_KEY | meta-llama/llama-3.3-70b-instruct:free | free variants come and go; page availability inconsistent when checked; free tier ~50 req/day |
  | mistral | MISTRAL_API_KEY | mistral-small-latest | alias for Mistral Small 4 per Mistral docs |
- System prompt: "You are the content engine of a tutoring app. Output ONLY valid JSON matching the given shape. No prose, no markdown fences."
  User payload: concept name + level beginner. Send only concept names — no personal data. Never log API keys.
- Tests (fake transport, no network): fallback on 429, invalid JSON -> repair -> next, all fail -> template, mock never calls network.

## 8. Frontend (React + Vite + Tailwind, one `src/api.js`, no router lib: a `view` state is fine)
**Styling:** AdaptiveAI design system (from the `prototype-html` mockup). `src/index.css` holds ONLY design tokens (`@theme`:
colours, fonts, radii, shadows, animations), the `lift` utility, the global focus style and the `prefers-reduced-motion` rule.
Components live in `src/ui/` and views import them from `ui/kit.jsx` only: `primitives` (Button, Card, Heading, Kicker, Chip,
StatusChip, Dot, IconDisc, Sticker), `data` (ConicRing, Meter, Segments, StatRows, StackBar), `feedback` (Skeleton, ErrorState,
InlineError, EmptyState, Callout), `controls` (ToggleGroup, TextField, ZoomControls, Kbd), `content` (CodeBlock, ConceptRow,
NumberBadge, Steps), `status.js` (one look per learning state and edge kind), `concepts.js` (icon + pastel per concept),
`icons.jsx` (every glyph), `art.jsx` (illustrations), `Shell.jsx` (top bar with pill nav, leave guard, page widths) and
`Question.jsx`. Views never restyle a button, chip or icon by hand: add a variant in `ui/` instead. Fonts (Outfit, DM Sans,
JetBrains Mono) load from the Google Fonts CDN in `index.html`; every stack has system fallbacks.

**Required views** (functional requirements unchanged; file names in brackets):
Login(name) [Onboarding] + NewGoal(cluster, deadline, hours) [Goals] · Diagnostic · Path = dashboard on top (% done, pacing, active branches,
certificates) + main list with branch lanes indented under the paused item + "Gap found in X" banner + certificates with PDF link
[Dashboard and Path, with Knowledge Map (prerequisite graph) and Route view (nested refresher branches, merge-back)] · Module (lesson, video
link, "Take test") [Workspace] · Test [Assessment] · Result (score, per-concept bars, explanations, outcome message, continue button)
· Verify (public, reads `/verify/<id>` from URL) + credentials list [Credential].
Status badges: passed / available / in progress / paused / locked.

**Accessibility (required):** every action reachable by keyboard with a visible focus ring; the knowledge map supports
arrow keys / Home / End; loading and errors are announced (`role="status"` / `role="alert"`); motion respects
`prefers-reduced-motion`; layouts work from 360px wide without horizontal page scroll.

**Lesson loading:** after 4s without a response show "Still generating your lesson…"; abort after 120s (above the backend's
90s budget) with a retryable error. Retrying is safe (GET; a finished live lesson is cached).

**Assessment submission:** at most one request in flight, 20s timeout, never retried automatically. Outcomes:
graded -> Result view · 409 already submitted -> "already graded" · other 409 -> "stale, start a new attempt" · other 4xx ->
"rejected, nothing graded" · timeout / network / 5xx -> "uncertain", answers kept, "Check again" re-sends (safe: the server
grades once). **Draft:** the attempt (answer-stripped questions as received), the selected answers and the current question
are kept in `sessionStorage` per user and attempt id, and restored after a page refresh. Never stored: answer keys,
explanations, scores or outcomes. The draft is cleared only on a server-confirmed outcome (graded, already graded, stale), on
a confirmed "Leave assessment", or when a newer attempt replaces it; never on timeout/network/5xx/other errors.

## 9. Acceptance (verify via TestClient in mock mode + manual)
A. Diagnostic skips concepts answered correctly. B. Failing a react_data_fetching test on js_fetch questions (with js_fetch skipped by
diagnostic) creates a js_fetch branch and pauses the parent. C. Passing the branch returns to the SAME parent item. D. Mastering all React
concepts issues a certificate; /verify/<id> says valid. E. Works with no API keys (mock) and, optionally, live.

## 10. Configuration (`.env` at the repo root; copy `.env.example`; never commit `.env`)
- `LLM_MODE` mock|live (read at API start; restart after changing) · `GROQ_API_KEY` `GEMINI_API_KEY` `OPENROUTER_API_KEY`
  `MISTRAL_API_KEY` (any subset; unset ones are skipped) · `DATABASE_URL` (default `sqlite:///./adaptiveai.db`, relative to the
  API's working directory, i.e. `backend/`) · `PUBLIC_BASE_URL` (optional).
- Values are unquoted; text after `#` is a comment. Variables already set in the shell win over `.env`.
- `PUBLIC_BASE_URL`: origin where the frontend is served (e.g. `https://learn.example.org`). When set to an `http(s)://` URL,
  the certificate PDF and `verify_url` show `<PUBLIC_BASE_URL>/verify/<id>` (trailing slash ignored). Unset or invalid ->
  relative `/verify/<id>` in the PDF; the app then builds the link from the browser's origin (safe for local development).
