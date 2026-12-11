"""Validate graph + question bank. Usage: python scripts/check_data.py  (exit 1 on problems)."""
import json
import sys
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "backend" / "app" / "data"
graph = json.loads((D / "webdev_graph.json").read_text())
bank = json.loads((D / "question_bank.json").read_text())
errs = []
ids = {c["id"] for c in graph["concepts"]}

for c in graph["concepts"]:
    for p in c["prereqs"]:
        if p not in ids:
            errs.append(f"{c['id']}: unknown prereq {p}")
for cl in graph["clusters"]:
    for cid in cl["concepts"]:
        if cid not in ids:
            errs.append(f"cluster {cl['id']}: unknown concept {cid}")

state = {}
def visit(n, stack=()):
    if state.get(n) == 2:
        return
    if state.get(n) == 1:
        errs.append("cycle: " + " -> ".join(stack + (n,)))
        return
    state[n] = 1
    for p in next(c for c in graph["concepts"] if c["id"] == n)["prereqs"]:
        if p in ids:
            visit(p, stack + (n,))
    state[n] = 2
for n in ids:
    visit(n)

for cid in ids:
    qs = bank.get(cid, [])
    if len(qs) < 5:
        errs.append(f"{cid}: needs >=5 questions, has {len(qs)}")
    for q in qs:
        if len(q["options"]) != 4 or len(set(q["options"])) != 4:
            errs.append(f"{q['id']}: need 4 distinct options")
        if not 0 <= q["correct_index"] < 4:
            errs.append(f"{q['id']}: bad correct_index")
        if q["concept_id"] != cid or not q["explanation"]:
            errs.append(f"{q['id']}: bad concept_id/explanation")

# Role templates (M3): each must validate and fit its default horizon at 10 h/week without demotion.
sys.path.insert(0, str(D.parents[1]))  # backend/, for the validator
from app.engine.curriculum import validate_curriculum  # noqa: E402

templates = sorted((D / "role_templates").glob("*.json"))
for f in templates:
    t = json.loads(f.read_text(encoding="utf-8"))
    missing = {"name", "role", "aliases", "default_weeks", "job_ready", "nodes"} - set(t)
    if missing or t.get("name") != f.stem:
        errs.append(f"{f.name}: missing {sorted(missing)} or name != file name")
        continue
    try:
        _, report = validate_curriculum({"role": t["role"], "rationale": "", "nodes": t["nodes"]},
                                        t["default_weeks"], 10, t["job_ready"])
        if not report["fits"] or report["dropped_edges"] or report["notes"]:
            errs.append(f"{f.name}: does not fit {t['default_weeks']} weeks at 10 h/week cleanly: {report}")
    except ValueError as e:
        errs.append(f"{f.name}: {e}")

# M5: skill dictionary and sample sources
from app.engine import skills  # noqa: E402

aliases = json.loads((D / "skill_aliases.json").read_text(encoding="utf-8"))
known = set(aliases["skills"])
seen_alias: dict[str, str] = {}
for k, sk in aliases["skills"].items():
    if not sk.get("label") or not sk.get("aliases"):
        errs.append(f"skill_aliases: {k} needs a label and aliases")
    for a in sk.get("aliases", []):
        if a != a.lower() or a.strip() != a:
            errs.append(f"skill_aliases: {k}: alias {a!r} must be lowercase and trimmed")
        if a in seen_alias and seen_alias[a] != k:
            errs.append(f"skill_aliases: alias {a!r} is in both {seen_alias[a]} and {k}")
        seen_alias[a] = k
for key, pinned in aliases["nodes"].items():
    if set(pinned) - known:
        errs.append(f"skill_aliases: node {key} pins unknown skills {sorted(set(pinned) - known)}")
samples = 0
for f in templates:
    t = json.loads(f.read_text(encoding="utf-8"))
    for n in t.get("nodes", []):
        if n.get("kind") != "project" and not skills.node_skills(n):
            errs.append(f"{f.name}: node {n['key']} maps to no skill in skill_aliases.json")
    sf = D / "web_samples" / f.name
    if not sf.exists():
        errs.append(f"web_samples/{f.name}: missing (every role template needs sample sources)")
        continue
    src = json.loads(sf.read_text(encoding="utf-8")).get("sources", [])
    samples += len(src)
    if len(src) < 3 or any(not (s.get("url", "").startswith("https://example.com/") and s.get("title")
                                and s.get("content")) for s in src):
        errs.append(f"web_samples/{f.name}: needs >= 3 sources with an example.com url, title and content")

# M6: topic question banks
from app.agents import assessment  # noqa: E402

node_questions = 0
for bf in sorted((D / "node_banks").glob("*.json")):
    tf = D / "role_templates" / bf.name
    if not tf.exists():
        errs.append(f"node_banks/{bf.name}: no role template with this name")
        continue
    nodes_bank = json.loads(bf.read_text(encoding="utf-8"))["nodes"]
    ids_seen: set[str] = set()
    for n in json.loads(tf.read_text(encoding="utf-8"))["nodes"]:
        if n.get("kind") == "project":
            continue
        keys = [f"s{i}" for i in range(len(n["subtopics"]))]
        qs = nodes_bank.get(n["key"], [])
        node_questions += len(qs)
        if len(qs) < 5:
            errs.append(f"node_banks/{bf.name}: {n['key']} needs >= 5 questions")
        for q in qs:
            why = assessment.lint_question(q, keys)
            if why or q.get("id") in ids_seen:
                errs.append(f"node_banks/{bf.name}: {q.get('id')}: {why or 'duplicate id'}")
            ids_seen.add(q.get("id"))
        if missing := set(keys) - {q.get("subtopic") for q in qs}:
            errs.append(f"node_banks/{bf.name}: {n['key']} has no question for {sorted(missing)}")
        if not any(q.get("difficulty") == "hard" for q in qs):
            errs.append(f"node_banks/{bf.name}: {n['key']} needs >= 1 question tagged difficulty hard (M10a)")
        if len(assessment.lint(qs, keys)) != len(qs):
            errs.append(f"node_banks/{bf.name}: {n['key']} has duplicate questions")

# Role packs (runtime data, gitignored): a broken one is only reported, the app skips it.
from app import role_packs  # noqa: E402

pack_dirs = sorted(p for p in role_packs.folder().iterdir() if p.is_dir()) if role_packs.folder().is_dir() else []
learned_ok = role_packs.load_all()
for d in pack_dirs:
    if d.name not in learned_ok:
        print(f"warning: role pack {d.name} is broken and skipped by the app")
for name in learned_ok:
    keys = {n["key"]: [st if isinstance(st, str) else st.get("key") for st in n.get("subtopics", [])]
            for n in learned_ok[name]["nodes"]}
    for key, qs in role_packs.bank(name).items():
        if key not in keys:
            print(f"warning: role pack {name}: bank topic {key} is not in its template")

print("\n".join(errs) or f"OK: {len(ids)} concepts, {sum(map(len, bank.values()))} questions, "
      f"{len(templates)} role templates, {len(known)} skills, {samples} sample sources, "
      f"{node_questions} topic questions, {len(learned_ok)} role packs")
sys.exit(1 if errs else 0)
