"""Manage role packs: what the AI designed for roles without a hand-written template (backend/learned/).

Usage: .venv\\Scripts\\python scripts\\role_packs.py [--list]
       ... --refresh NAME            archive the current design; the next live build for the role designs a new version
       ... --promote NAME [--force]  copy a complete pack into backend/app/data (then review it and run check_data.py)
       ... --prewarm NAME [--level beginner]   fill the pack's questions now (live mode, PACK_PREWARM_DAILY applies)
       ... --backfill [--dry-run]    link older AI roadmaps (cluster "custom") to their role's pack, creating one
       ... --delete NAME
Each pack has template.json (topics, version), bank.json (verified questions, grows over time) and sources.json.
A topic's questions are used once it has 6 covering every subtopic ("ready").
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)  # DATABASE_URL and LEARNED_DIR are relative to backend/, like `make api`
from app import config, role_packs  # noqa: E402


def _list() -> int:
    found = role_packs.load_all()
    if not found:
        print(f"No role packs in {role_packs.folder()}")
    for name, t in found.items():
        st = role_packs.status(name)
        aliases = f" (also: {', '.join(t.get('aliases', []))})" if t.get("aliases") else ""
        print(f"{name} v{st['version']}: {t['role']}{aliases} - {len(t['nodes'])} topics, {st['ready']}/{st['topics']} "
              f"ready, {st['questions']} questions, {len(role_packs.sources(name))} sources; by "
              f"{t.get('provider', '?')}, saved {t.get('created_at', '?')}, reused {t.get('uses', 0)}x")
    return 0


def _prewarm(name: str, level: str) -> int:
    if config.LLM_MODE != "live":
        print("--prewarm needs LLM_MODE=live (mock mode never calls a model)")
        return 1
    if role_packs.template_of(name) is None:
        print(f"no role pack named {name}")
        return 1
    from app.agents import orchestrator
    from app.db import SessionLocal, engine, migrate
    migrate()
    with SessionLocal() as db:
        job = orchestrator.queue_prewarm(db, name, level)
        db.commit()
        job_id = job.id
    orchestrator.run_job(engine, job_id)
    with SessionLocal() as db:
        from app.models import Job
        job = db.get(Job, job_id)
        print(f"job {job_id}: {job.status} - {(job.progress or {}).get('message', '')} {job.error or ''}".strip())
    return _list()


def _backfill(dry_run: bool) -> int:
    from app.db import SessionLocal, migrate
    migrate()
    with SessionLocal() as db:
        lines = role_packs.backfill(db, dry_run)
        if not dry_run:
            db.commit()
    print("\n".join(lines) or "Nothing to backfill: no AI roadmap has cluster 'custom'.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--delete", metavar="NAME")
    ap.add_argument("--refresh", metavar="NAME")
    ap.add_argument("--promote", metavar="NAME")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--prewarm", metavar="NAME")
    ap.add_argument("--level", default="beginner")
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.delete:
        ok = role_packs.delete(a.delete)
        print(f"deleted {a.delete}" if ok else f"no role pack named {a.delete}")
        return 0 if ok else 1
    if a.refresh:
        v = role_packs.refresh(a.refresh)
        print(f"archived {a.refresh} v{v}; the next live build for this role designs v{v + 1}" if v
              else f"no current role pack named {a.refresh}")
        return 0 if v else 1
    if a.promote:
        try:
            paths = role_packs.promote(a.promote, config.DATA_DIR, a.force)
        except ValueError as e:
            print(f"not promoted: {e}")
            return 1
        print("wrote " + ", ".join(str(p.relative_to(ROOT)) for p in paths))
        print("Review them (aliases, skill mapping in skill_aliases.json), then fix what check_data.py reports:")
        return subprocess.call([sys.executable, str(ROOT / "scripts" / "check_data.py")])
    if a.prewarm:
        return _prewarm(a.prewarm, a.level)
    if a.backfill:
        return _backfill(a.dry_run)
    return _list()


if __name__ == "__main__":
    sys.exit(main())
