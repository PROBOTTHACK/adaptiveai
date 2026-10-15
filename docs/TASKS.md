# Milestones (4 sessions; one per session; `/next` starts the first unchecked one, `/wrap` finishes it)

Done = `make test` green, works in mock mode, committed, this file ticked, CLAUDE.md "Current status" updated.

- [x] **L1 Core engine + DB** (heaviest, the real project)
  Scaffold `backend/` (requirements.txt: fastapi uvicorn sqlalchemy pydantic httpx reportlab pyyaml pytest; `.env` loading),
  `db.py`, `models.py`, `config.py`, `engine/graph.py grader.py test_builder.py path_builder.py branching.py pacing.py`.
  Unit tests (in-memory SQLite, no API, no LLM) MUST cover: grader pass/fail rule; test composition (3 own + prereqs, no repeats);
  path skips diagnostic-correct concepts and is topologically ordered; fail on js_fetch question -> branch + parent paused;
  passing the branch -> parent `in_progress` (same item); depth cap 2; max 3 mini-modules; passed prerequisites never branch;
  certificate eligibility; pacing. Write branching tests FIRST.

- [x] **L2 API + LLM lesson generator**
  `schemas.py routers.py main.py llm.py services/certificate.py`, `backend/providers.yaml`, `.env.example` already exists.
  One end-to-end `test_api_flow.py` via TestClient in mock mode covering acceptance A-D. `test_llm.py` with fake transport.
  `scripts/seed_demo.py`: demo user whose path has js_* skipped, so failing react_data_fetching on fetch questions shows a branch.

- [x] **L3 Frontend**
  `frontend/` Vite + React + Tailwind per SPEC section 8. Single `api.js`. Verify with `npm run build` (no browser needed);
  fix type/lint/build errors only. Dev proxy `/api` -> `localhost:8000` (or CORS in FastAPI).
  Done: "Ink & Signal" redesign (dashboard, knowledge map, route view with nested branches, lesson workspace, diagnostic,
  assessment with timeout/duplicate-submit protection and error recovery, result, credentials/verify) + `test_submit_endpoint.py`.
  Evidence: `npm run build`, 30 `npm test` unit tests, 42 backend tests green; browser flows verified manually by the user.

- [ ] **L4 Polish + README**
  Friendly error/loading states, README (setup, run, demo script that proves acceptance A-E), final `make test`, final commit.
  Optional only if time remains: `scripts/prewarm.py` to pre-generate lessons for all 9 concepts.
