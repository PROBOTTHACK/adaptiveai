"""Read the LLM trace (backend/logs/llm_trace.jsonl, or LLM_TRACE_FILE): where a build stopped and what was prompted.

Usage: .venv\\Scripts\\python scripts\\llm_trace.py [--goal N] [--job N] [--task T] [--last N] [--full] [--failed]
  default: the last 40 lines, one per provider request / job stage, prompts shortened
  --full    print the whole system + user prompt and the raw response of each call
  --failed  only calls that did not succeed (timeouts, invalid output, rate limits...)
  --stats   how many LLM calls were made: agent_runs (the database) per day x task x provider, plus the number of
            provider HTTP requests in the trace (retries and failed requests included). With --goal, --days N (7).
"""
import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import config  # noqa: E402
from app.engine import usage  # noqa: E402
from app.llm import trace  # noqa: E402


def line(r: dict) -> str:
    when = r.get("at", "")[11:23]
    where = " ".join(f"{k}={r[k]}" for k in ("goal_id", "job_id") if r.get(k) is not None)
    if r["event"] == "job":
        return f"{when} JOB   {r.get('job')} {r.get('status')} {where} {r.get('error', '')}".rstrip()
    if r["event"] == "job_stage":
        return f"{when} STAGE {r.get('stage')} ({r.get('done')}/{r.get('of')}) {where} {r.get('message', '')}"
    who = f"{r.get('provider', '')}/{r.get('model', '')}".strip("/")
    stats = " ".join(f"{k}={r[k]}" for k in ("attempt", "latency_s", "timeout_s", "tokens_in", "tokens_out")
                     if r.get(k) is not None)
    detail = f" - {r['detail'][:160]}" if r.get("detail") else ""
    return f"{when} CALL  {r.get('task')} [{r.get('outcome')}] {who} {stats} {where}{detail}"


stats = usage.stats  # the same numbers as the AI usage page (GET /usage)


def print_stats(goal: int | None, days: int, trace_file: str | None) -> None:
    from sqlalchemy.exc import OperationalError

    from app.db import SessionLocal
    from app.usage_routes import load_requests, load_runs, since

    ids = None if goal is None else [goal]
    with SessionLocal() as db:
        rows = stats(load_runs(db, since(days), ids))
        try:
            req = usage.requests_summary(load_requests(db, since(days), ids))
        except OperationalError:  # the API has not migrated this database to 0012 yet
            req = usage.requests_summary([])
    scope = f"goal {goal}" if goal is not None else "whole app"
    print(f"Agent calls (agent_runs), last {days} days, {scope}:")
    print(f"{'day':10} {'task':18} {'provider':10} {'calls':>5} {'ok':>4} {'fallbk':>6} {'fail':>4} {'avg s':>6} "
          f"{'tok in':>8} {'tok out':>8}")
    for r in rows:
        print(f"{r['day']:10} {r['task'][:18]:18} {r['provider'][:10]:10} {r['calls']:>5} {r['ok']:>4} "
              f"{r['fallback']:>6} {r['failed']:>4} {r['avg_s']:>6} {r['tokens_in']:>8} {r['tokens_out']:>8}")
    print(f"Total: {sum(r['calls'] for r in rows)} agent calls, {sum(r['tokens_in'] for r in rows)} tokens in, "
          f"{sum(r['tokens_out'] for r in rows)} tokens out")
    print(f"\nProvider requests by model (llm_requests), last {days} days, {scope}:")
    print(f"{'model':48} {'req':>5} {'ok':>4} {'p95 s':>6} {'tok in':>8} {'tok out':>8}  outcomes")
    for m in req["by_model"]:
        slot = f"{m['provider']}/{m['model']}"
        outcomes = ", ".join(f"{k} {v}" for k, v in sorted(m["outcomes"].items()))
        flags = f"  [{', '.join(m['flags'])}]" if m["flags"] else ""
        print(f"{slot[:48]:48} {m['requests']:>5} {m['ok']:>4} {m['p95_ms'] / 1000:>6.1f} {m['tokens_in']:>8} "
              f"{m['tokens_out']:>8}  {outcomes}{flags}")
    for p in req["by_provider"]:
        print(f"  {p['provider']:12} {p['requests']:>5} requests, {p['ok']} ok ({round(p['ok_rate'] * 100)}%), "
              f"{p['models']} models")
    t = req["totals"]
    print(f"All providers: {t['requests']} requests, {t['ok']} ok, {t['failed']} failed, {t['invalid']} invalid, "
          f"{t['tokens_in']} tokens in, {t['tokens_out']} tokens out")
    if not t["requests"]:
        print("(No rows yet: requests are recorded from Alembic 0012 on; restart the API to migrate.)")
    import os

    from app import llm
    from app.llm import caps
    limits = caps.status([p for p in llm.load_providers() if os.getenv(p["key_env"])])
    if limits:
        print("\nDaily limits (providers.yaml daily_caps, or a daily-quota 429 today):")
        for x in limits:
            used = f"{x['used_today']} / {x['cap']}" if x["cap"] else f"{x['used_today']}"
            state = "LIMIT REACHED" if x["reached"] else "ok"
            print(f"  {x['provider']}/{x['model']:<40} {used:>12} today  {state:<13} resets {x['resets_at']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--goal", type=int)
    ap.add_argument("--job", type=int)
    ap.add_argument("--task")
    ap.add_argument("--last", type=int, default=40)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--failed", action="store_true")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--file", default=None, help="trace file (default: LLM_TRACE_FILE)")
    a = ap.parse_args()
    if a.stats:
        print_stats(a.goal, a.days, a.file)
        return 0
    rows = trace.read(a.file)
    if not rows:
        print(f"No trace lines in {a.file or config.LLM_TRACE_FILE} (is LLM_TRACE on and has the API run?)")
        return 0
    rows = [r for r in rows if (a.goal is None or r.get("goal_id") == a.goal) and (a.job is None or r.get("job_id") == a.job)
            and (a.task is None or r.get("task") == a.task)
            and (not a.failed or (r["event"] == "llm_call" and r.get("outcome") not in ("ok", "mock")))]
    for r in rows[-a.last:]:
        print(line(r))
        if a.full and r["event"] == "llm_call":
            for k in ("system", "user", "response"):
                if r.get(k):
                    print(f"  --- {k} ---\n" + "\n".join("  " + x for x in str(r[k]).splitlines()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
