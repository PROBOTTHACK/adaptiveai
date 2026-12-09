"""List or delete role packs: what the AI designed for roles without a hand-written template (backend/learned/).

Usage: .venv\\Scripts\\python scripts\\role_packs.py [--list] [--delete <name>]
Each pack has template.json (topics), bank.json (verified questions, grows over time) and sources.json. Deleting one
makes the next goal for that role ask the AI for a fresh design (live mode). Promote a good pack by copying its files
into backend/app/data/ (role_templates/, node_banks/, web_samples/).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import role_packs  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--delete", metavar="NAME")
    a = ap.parse_args()
    if a.delete:
        ok = role_packs.delete(a.delete)
        print(f"deleted {a.delete}" if ok else f"no role pack named {a.delete}")
        return 0 if ok else 1
    found = role_packs.load_all()
    if not found:
        print(f"No role packs in {role_packs.folder()}")
    for name, t in found.items():
        bank = role_packs.bank(name)
        aliases = f" (also: {', '.join(t.get('aliases', []))})" if t.get("aliases") else ""
        print(f"{name}: {t['role']}{aliases} - {len(t['nodes'])} topics, {sum(map(len, bank.values()))} questions for "
              f"{len(bank)} topics, {len(role_packs.sources(name))} sources; by {t.get('provider', '?')}, "
              f"saved {t.get('created_at', '?')}, reused {t.get('uses', 0)}x")
    return 0


if __name__ == "__main__":
    sys.exit(main())
