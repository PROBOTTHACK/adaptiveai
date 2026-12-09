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
