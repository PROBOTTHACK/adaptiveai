# Data Model (SQLAlchemy)

- **User**: id, email, password_hash, created_at
- **Goal**: id, user_id, prompt, deadline, weekly_hours, structured_goal (JSON), status
- **ConceptMastery**: id, user_id, goal_id, concept_id, confidence (0-1), mastered (bool), updated_at
- **PathItem**: id, goal_id, concept_ids (JSON list), title, position, status, branch_id (nullable),
  kind ("main" | "branch"), cluster_id
- **Branch**: id, goal_id, parent_item_id, depth, gap_concept_ids (JSON), status ("active" | "resolved"), created_at
- **ModuleContent**: id, concept_key (e.g. "js_fetch_api:beginner"), content (JSON: summary, snippets, practice, videos),
  created_at  — CACHE, shared across users
- **TestAttempt**: id, item_id, user_id, questions (JSON incl. answers, server-side only), responses (JSON),
  overall_score, concept_scores (JSON), passed (bool), created_at
- **VideoCache**: id, concept_id, results (JSON), fetched_at
- **Certificate**: id, user_id, cluster_id, public_id (uuid4 short), issued_at, pdf_path

## Knowledge graph file: `backend/app/data/webdev_graph.json`
```json
{
  "concepts": [
    {"id": "html_basics", "name": "HTML Basics", "prereqs": [], "cluster": "frontend_foundations"},
    {"id": "js_async_promises", "name": "Promises & async/await", "prereqs": ["js_functions_scope"], "cluster": "javascript"},
    {"id": "js_fetch_api", "name": "Fetch API", "prereqs": ["js_async_promises"], "cluster": "javascript"},
    {"id": "react_data_fetching", "name": "Data fetching in React", "prereqs": ["react_state_hooks", "js_fetch_api"], "cluster": "react"}
  ],
  "clusters": [
    {"id": "react", "name": "React Mastery", "concepts": ["react_basics", "react_state_hooks", "react_data_fetching"]}
  ]
}
```
Seed the full graph (~20-25 concepts): HTML, CSS (basics, layout/flexbox/grid), JS (basics, functions/scope,
DOM, async/promises, fetch), Git basics, React (basics, props/components, state/hooks, data fetching, routing),
Node/Express (node basics, express routing, REST design, middleware), databases (SQL basics), auth basics,
deployment (hosting basics, CI/CD basics).
Clusters double as certificates: Frontend Foundations, JavaScript, React Mastery, Backend (Node/Express), Deployment.

## LLM call log (observability for the router)
- **LLMCallLog**: id, task, provider, model, tier, status (`ok|rate_limited|timeout|invalid_json|invalid_semantic|auth_error|server_error`),
  latency_ms, prompt_tokens, completion_tokens (nullable), error_message (truncated), created_at.
Used to tune providers.yaml and to show in the report which providers served how many requests.
Also add nullable `served_by` (string) to ModuleContent.
