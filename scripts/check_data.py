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

print("\n".join(errs) or f"OK: {len(ids)} concepts, {sum(map(len, bank.values()))} questions, "
      f"{len(templates)} role templates")
sys.exit(1 if errs else 0)
