"""Read the LLM trace (backend/logs/llm_trace.jsonl, or LLM_TRACE_FILE): where a build stopped and what was prompted.

Usage: .venv\\Scripts\\python scripts\\llm_trace.py [--goal N] [--job N] [--task T] [--last N] [--full] [--failed]
  default: the last 40 lines, one per provider request / job stage, prompts shortened
  --full    print the whole system + user prompt and the raw response of each call
  --failed  only calls that did not succeed (timeouts, invalid output, rate limits...)
"""
import argparse
import sys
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--goal", type=int)
    ap.add_argument("--job", type=int)
    ap.add_argument("--task")
    ap.add_argument("--last", type=int, default=40)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--failed", action="store_true")
    ap.add_argument("--file", default=None, help="trace file (default: LLM_TRACE_FILE)")
    a = ap.parse_args()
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
