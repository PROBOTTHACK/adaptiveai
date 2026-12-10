"""AI usage numbers (M9a dashboard + `scripts/llm_trace.py --stats`): pure functions over `agent_runs` rows and LLM
trace lines. No database, no LLM. Rows are dicts: created_at, task, provider, model, ok, fallback_used, latency_ms,
tokens_in, tokens_out, error."""
from collections import Counter, defaultdict

FAILING_MIN_CALLS = 3
FAILING_RATE = 0.3      # share of calls that did not succeed
FALLBACK_RATE = 0.5     # share of calls that ended on the fallback


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile (p in 0..100); 0 for no values."""
    if not values:
        return 0.0
    xs = sorted(values)
    k = max(0, min(len(xs) - 1, -(-len(xs) * p // 100) - 1))
    return float(xs[int(k)])


def _group(rows: list[dict]) -> dict:
    lat = [r.get("latency_ms") or 0 for r in rows]
    calls = len(rows)
    ok = sum(1 for r in rows if r.get("ok"))
    fallback = sum(1 for r in rows if r.get("fallback_used"))
    return {"calls": calls, "ok": ok, "fallback": fallback, "failed": sum(
        1 for r in rows if not r.get("ok") and not r.get("fallback_used")),
            "ok_rate": round(ok / calls, 3) if calls else 0.0,
            "p50_ms": percentile(lat, 50), "p95_ms": percentile(lat, 95),
            "avg_ms": round(sum(lat) / calls) if calls else 0,
            "tokens_in": sum(r.get("tokens_in") or 0 for r in rows),
            "tokens_out": sum(r.get("tokens_out") or 0 for r in rows),
            "errors": dict(Counter((r.get("error") or "").split(":")[0] for r in rows if r.get("error")))}


def flags(g: dict, budget_s: float | None) -> list[str]:
    out = []
    if g["calls"] >= FAILING_MIN_CALLS and 1 - g["ok_rate"] >= FAILING_RATE:
        out.append("failing")
    if budget_s and g["p95_ms"] > budget_s * 1000:
        out.append("slow")
    if g["calls"] and g["fallback"] / g["calls"] >= FALLBACK_RATE:
        out.append("fallback-heavy")
    return out


def stats(runs: list[dict]) -> list[dict]:
    """day x task x provider groups, sorted (the `--stats` table)."""
    groups: dict[tuple, list] = defaultdict(list)
    for r in runs:
        groups[(str(r["created_at"])[:10], r["task"], r.get("provider") or "-")].append(r)
    out = []
    for (d, t, p), rows in sorted(groups.items()):
        g = _group(rows)
        out.append({"day": d, "task": t, "provider": p, **g, "avg_s": round(g["avg_ms"] / 1000, 1)})
    return out


def summarize(runs: list[dict], budgets: dict[str, float] | None = None) -> dict:
    """Totals, per task x provider/model (with flags) and per day (calls, failures, fallbacks)."""
    budgets = budgets or {}
    by_task: dict[tuple, list] = defaultdict(list)
    by_day: dict[str, list] = defaultdict(list)
    for r in runs:
        by_task[(r["task"], r.get("provider") or "-", r.get("model") or "")].append(r)
        by_day[str(r["created_at"])[:10]].append(r)
    tasks = []
    for (task, provider, model), rows in sorted(by_task.items()):
        g = _group(rows)
        tasks.append({"task": task, "provider": provider, "model": model, **g,
                      "budget_s": budgets.get(task), "flags": flags(g, budgets.get(task))})
    days = [{"day": d, **{k: v for k, v in _group(rows).items() if k in ("calls", "ok", "fallback", "failed")}}
            for d, rows in sorted(by_day.items())]
    return {"totals": _group(runs), "by_task": tasks, "by_day": days,
            "flags": [{"task": t["task"], "provider": t["provider"], "model": t["model"], "flags": t["flags"]}
                      for t in tasks if t["flags"]]}


def _req_group(rows: list[dict]) -> dict:
    lat = [r.get("latency_ms") or 0 for r in rows]
    n = len(rows)
    ok = sum(1 for r in rows if r.get("outcome") == "ok")
    usable = sum(1 for r in rows if r.get("outcome") in ("ok", "invalid"))  # the model answered
    return {"requests": n, "ok": ok, "ok_rate": round(ok / n, 3) if n else 0.0,
            "failed": n - usable, "invalid": usable - ok,
            "p50_ms": percentile(lat, 50), "p95_ms": percentile(lat, 95),
            "tokens_in": sum(r.get("tokens_in") or 0 for r in rows),
            "tokens_out": sum(r.get("tokens_out") or 0 for r in rows),
            "outcomes": dict(Counter(r.get("outcome") or "?" for r in rows)),
            "last_at": str(max(str(r.get("created_at")) for r in rows)) if rows else None}


def model_flags(g: dict) -> list[str]:
    out = []
    if g["requests"] >= FAILING_MIN_CALLS and g["failed"] / g["requests"] >= FAILING_RATE:
        out.append("failing")
    if g["requests"] and all(k.startswith("http_4") and not k.startswith("http_429") for k in g["outcomes"]):
        out.append("rejected")  # only 4xx answers: bad key, no free access or unknown model
    return out


def requests_summary(rows: list[dict], limits: list[dict] | None = None) -> dict:
    """`llm_requests` rows: each provider/model on its own, each provider in total, everything together, per day.
    `limits` (llm/caps.status): models whose daily quota is used up get the `cap_reached` flag."""
    capped = {(x["provider"], x["model"]) for x in limits or [] if x.get("reached")}
    by_model: dict[tuple, list] = defaultdict(list)
    by_provider: dict[str, list] = defaultdict(list)
    by_day: dict[str, list] = defaultdict(list)
    for r in rows:
        by_model[(r["provider"], r.get("model") or "")].append(r)
        by_provider[r["provider"]].append(r)
        by_day[str(r["created_at"])[:10]].append(r)
    models = []
    for (provider, model), rs in sorted(by_model.items()):
        g = _req_group(rs)
        flags = model_flags(g) + (["cap_reached"] if (provider, model) in capped else [])
        models.append({"provider": provider, "model": model, **g, "flags": flags})
    providers = [{"provider": p, **_req_group(rs), "models": len({r.get("model") for r in rs})}
                 for p, rs in sorted(by_provider.items())]
    days = [{"day": d, "requests": len(rs), "ok": sum(1 for r in rs if r.get("outcome") == "ok"),
             "invalid": sum(1 for r in rs if r.get("outcome") == "invalid"),
             "failed": sum(1 for r in rs if r.get("outcome") not in ("ok", "invalid"))}
            for d, rs in sorted(by_day.items())]
    return {"totals": _req_group(rows), "by_model": models, "by_provider": providers, "by_day": days}


def slots(trace_rows: list[dict]) -> list[dict]:
    """Provider HTTP requests in the trace per provider/model: counts per outcome (ok, http_429, http_5xx, timeout,
    invalid, error:...) and a `failing` flag. Shows models that fail even when a later fallback succeeded."""
    groups: dict[str, Counter] = defaultdict(Counter)
    for r in trace_rows:
        if r.get("event") == "llm_call" and r.get("provider"):
            groups[f"{r['provider']}/{r.get('model', '')}".rstrip("/")][r.get("outcome") or "?"] += 1
    out = []
    for slot, c in sorted(groups.items()):
        n = sum(c.values())
        bad = n - c.get("ok", 0) - c.get("invalid", 0)
        out.append({"slot": slot, "requests": n, "outcomes": dict(c),
                    "failing": n >= FAILING_MIN_CALLS and bad / n >= FAILING_RATE})
    return out
