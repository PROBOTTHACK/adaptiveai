"""Run every check without GNU Make (Windows-friendly). Stops at the first failing step; exit code 0 = all green.

Usage (repo root):  .venv\\Scripts\\python scripts\\test_all.py [--quick]
  default: backend tests, data check, frontend unit tests, production build
  --quick: backend + frontend unit tests only (what `make test` runs)
Tests run in mock mode on in-memory SQLite: no database is touched and no LLM provider is called.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def steps(quick: bool) -> list[tuple[str, list[str], Path]]:
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    py = sys.executable  # the interpreter running this script (use the project's venv)
    out = [("backend tests", [py, "-m", "pytest", "-q", "-x", "--tb=short", "-p", "no:cacheprovider"], ROOT / "backend")]
    if not quick:
        out.append(("data check", [py, "scripts/check_data.py"], ROOT))
    out.append(("frontend tests", [npm, "test", "--silent"], ROOT / "frontend") if npm else ("frontend tests", [], ROOT))
    if not quick:
        out.append(("production build", [npm, "run", "build", "--silent"], ROOT / "frontend") if npm else ("production build", [], ROOT))
    return out


def main() -> int:
    quick = "--quick" in sys.argv[1:]
    env = {**os.environ, "LLM_MODE": "mock"}
    results = []
    for name, cmd, cwd in steps(quick):
        if not cmd:
            print(f"FAIL  {name}: npm not found on PATH (install Node.js 20+)")
            return 1
        print(f"----  {name}", flush=True)
        start = time.monotonic()
        code = subprocess.run(cmd, cwd=cwd, env=env).returncode
        results.append((name, code, time.monotonic() - start))
        if code:
            break
    print()
    for name, code, secs in results:
        print(f"{'ok  ' if code == 0 else 'FAIL'}  {name} ({secs:.1f}s)")
    failed = [n for n, c, _ in results if c]
    print("ALL GREEN" if not failed else f"STOPPED: {failed[0]} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
