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
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import config  # noqa: E402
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


def stats(runs: list[dict]) -> list[dict]:
    """Group agent_runs rows (dicts: created_at, task, provider, ok, fallback_used, latency_ms, tokens_in, tokens_out)
    by day x task x provider. Sorted by day, task, provider."""
    groups: dict[tuple, dict] = defaultdict(lambda: {"calls": 0, "ok": 0, "fallback": 0, "failed": 0, "latency_ms": 0,
                                                       "tokens_in": 0, "tokens_out": 0})
    for r in runs:
        g = groups[(str(r["created_at"])[:10], r["task"], r["provider"] or "-")]
        g["calls"] += 1
        g["ok"] += 1 if r["ok"] else 0
        g["fallback"] += 1 if r["fallback_used"] else 0
        g["failed"] += 0 if r["ok"] or r["fallback_used"] else 1
        g["latency_ms"] += r["latency_ms"] or 0
        g["tokens_in"] += r["tokens_in"] or 0
        g["tokens_out"] += r["tokens_out"] or 0
    return [{"day": d, "task": t, "provider": p, **g, "avg_s": round(g["latency_ms"] / g["calls"] / 1000, 1)}
            for (d, t, p), g in sorted(groups.items())]


def print_stats(goal: int | None, days: int, trace_file: str | None) -> None:
    from app.db import SessionLocal
    from app.models import AgentRun

    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    with SessionLocal() as db:
        q = db.query(AgentRun).filter(AgentRun.created_at >= since)
        if goal is not None:
            q = q.filter(AgentRun.goal_id == goal)
        runs = [{c: getattr(r, c) for c in ("created_at", "task", "provider", "ok", "fallback_used", "latency_ms",
                                              "tokens_in", "tokens_out")} for r in q]
    rows = stats(runs)
    scope = f"goal {goal}" if goal is not None else "all goals"
    print(f"Agent calls (agent_runs), last {days} days, {scope}:")
    print(f"{'day':10} {'task':18} {'provider':10} {'calls':>5} {'ok':>4} {'fallbk':>6} {'fail':>4} {'avg s':>6} "
          f"{'tok in':>8} {'tok out':>8}")
    for r in rows:
        print(f"{r['day']:10} {r['task'][:18]:18} {r['provider'][:10]:10} {r['calls']:>5} {r['ok']:>4} "
              f"{r['fallback']:>6} {r['failed']:>4} {r['avg_s']:>6} {r['tokens_in']:>8} {r['tokens_out']:>8}")
    print(f"Total: {sum(r['calls'] for r in rows)} agent calls, {sum(r['tokens_in'] for r in rows)} tokens in, "
          f"{sum(r['tokens_out'] for r in rows)} tokens out")
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    reqs = [r for r in trace.read(trace_file) if r["event"] == "llm_call" and r.get("provider")
            and r.get("at", "") >= cutoff and (goal is None or r.get("goal_id") == goal)]
    if reqs:
        print(f"Provider HTTP requests in the trace: {len(reqs)} "
              f"({sum(1 for r in reqs if r.get('outcome') == 'ok')} ok)")


def main() -> int:
    ap =argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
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
