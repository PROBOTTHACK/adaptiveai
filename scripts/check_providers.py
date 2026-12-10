"""Check every configured LLM provider and model against the live APIs (uses the keys in .env).

Usage: .venv\\Scripts\\python scripts\\check_providers.py [--provider NAME] [--no-probe] [--free]
  For each provider: GET /models (does each configured model still exist?), then ONE tiny JSON-mode request per
  configured model (max 256 output tokens: reasoning models need room) and its HTTP status + latency. --free also lists OpenRouter's free models
  (price 0) that support response_format. Prints no keys. Each probe is one small free-tier request.
"""
import argparse
import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import config  # noqa: E402,F401  (loads .env)
from app.llm import _attempts, load_providers  # noqa: E402

PROBE = [{"role": "system", "content": 'Reply with JSON only: {"ok": true}'}, {"role": "user", "content": "ping"}]


def list_models(client: httpx.Client, p: dict, key: str) -> tuple[int | None, list[dict]]:
    try:
        r = client.get(f"{p['base_url'].rstrip('/')}/models", headers={"Authorization": f"Bearer {key}"}, timeout=20)
    except httpx.HTTPError:
        return None, []
    if r.status_code != 200:
        return r.status_code, []
    body = r.json()
    return 200, body.get("data") or body.get("models") or []


def model_ids(models: list[dict]) -> set[str]:
    """IDs as sent in requests (Gemini's OpenAI endpoint lists `models/<id>`)."""
    return {str(m.get("id", "")).removeprefix("models/") for m in models}


def free_with_json(models: list[dict]) -> list[str]:
    """OpenRouter: models priced 0 that accept response_format."""
    out = []
    for m in models:
        pricing = m.get("pricing") or {}
        free = all(str(pricing.get(k, "1")) in ("0", "0.0") for k in ("prompt", "completion"))
        if free and "response_format" in (m.get("supported_parameters") or []):
            out.append(m["id"])
    return sorted(out)


def probe(client: httpx.Client, slot: dict, key: str) -> tuple[str, float, str]:
    """(status, seconds, short note) for one tiny JSON-mode request."""
    started = time.monotonic()
    try:
        r = client.post(f"{slot['base_url'].rstrip('/')}/chat/completions", timeout=45,
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": slot["model"], "messages": PROBE, "temperature": 0, "max_tokens": 256,
                              "response_format": {"type": "json_object"}})
    except httpx.TimeoutException:
        return "timeout", time.monotonic() - started, ""
    except httpx.HTTPError as e:
        return "network", time.monotonic() - started, type(e).__name__
    note = ""
    if r.status_code != 200:
        try:
            body = r.json()
            body = body[0] if isinstance(body, list) and body else body
            err = (body.get("error") if isinstance(body, dict) else body) or {}
            note = str(err.get("message") if isinstance(err, dict) else err)[:140]
        except ValueError:
            note = r.text[:140]
    return str(r.status_code), time.monotonic() - started, note


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--provider")
    ap.add_argument("--no-probe", action="store_true")
    ap.add_argument("--free", action="store_true")
    ap.add_argument("--list", action="store_true", help="print every model id the provider lists")
    a = ap.parse_args()
    providers = [p for p in load_providers() if a.provider in (None, p["name"])]
    with httpx.Client() as client:
        for p in providers:
            key = os.getenv(p["key_env"], "")
            print(f"\n== {p['name']} ({p['base_url']})")
            if not key:
                print(f"   no {p['key_env']} in .env: skipped")
                continue
            status, models = list_models(client, p, key)
            ids = model_ids(models)
            print(f"   GET /models -> {status}, {len(ids)} models")
            if a.list:
                print("   " + ", ".join(sorted(ids)))
            if a.free and models:
                print("   free + JSON mode: " + (", ".join(free_with_json(models)) or "none"))
            for slot in _attempts([p]):
                listed = "listed" if slot["model"] in ids else ("NOT LISTED" if ids else "?")
                if a.no_probe:
                    print(f"   {slot['model']:45} {listed}")
                    continue
                code, secs, note = probe(client, slot, key)
                print(f"   {slot['model']:45} {listed:10} -> {code:7} {secs:5.1f}s {note}")
                time.sleep(float(p.get("min_interval", 2)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
