"""Validate graph + question bank + curated lesson videos. Usage: python scripts/check_data.py  (exit 1 on problems)."""
import json
import re
import sys
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "backend" / "app" / "data"
graph = json.loads((D / "webdev_graph.json").read_text())
bank = json.loads((D / "question_bank.json").read_text())
videos = json.loads((D / "videos.json").read_text(encoding="utf-8"))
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

for cid in ids:
    vs = videos.get(cid, [])
    if len(vs) < 3:
        errs.append(f"{cid}: needs >=3 curated videos, has {len(vs)}")
    if len({v.get("id") for v in vs}) != len(vs):
        errs.append(f"{cid}: duplicate video ids")
    for v in vs:
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", v.get("id", "")) or not v.get("title") or not v.get("channel"):
            errs.append(f"{cid}: bad video entry {v}")
for cid in set(videos) - ids:
    errs.append(f"videos.json: unknown concept {cid}")

print("\n".join(errs) or f"OK: {len(ids)} concepts, {sum(map(len, bank.values()))} questions, {sum(map(len, videos.values()))} videos")
sys.exit(1 if errs else 0)
