"""LLM access: provider fallback (`complete_json`, the low-level call) + lesson generation. Mock mode / any failure ->
template lesson. Every feature calls `llm.router.generate(task, ...)`, which orders providers per task profile
(`llm_tasks.yaml`), enforces budgets and the concurrency cap, and logs each call to `agent_runs`."""
import json
import logging
import os
import re
import time
from pathlib import Path

import httpx
import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from app import config
from app.engine import graph
from app.models import ModuleContent

log = logging.getLogger(__name__)
PROVIDERS_FILE = Path(__file__).resolve().parents[2] / "providers.yaml"
SYSTEM_PROMPT = ("You are the content engine of a tutoring app. Output ONLY valid JSON matching the given shape. "
                 "No prose, no markdown fences.")
SHAPE = ('{"title": str, "summary": str (150-250 words), "key_points": [3-5 str], '
         '"snippets": [1-2 {"language": str, "title": str, "code": str, "explanation": str}], '
         '"practice": {"title": str, "description": str, "steps": [str]}}')
MIN_GAP_S, COOLDOWN_S, TIMEOUT_S = 2.0, 60.0, 60.0
# total per lesson (llm_tasks.yaml); no call or repair starts after it (the frontend waits 120s)
LESSON_BUDGET_S = float(config.TASK_PROFILES["lesson"]["budget_s"])
_cooldown_until: dict[str, float] = {}
_last_call: dict[str, float] = {}  # provider name -> time of its last request


class Snippet(BaseModel):
    language: str
    title: str
    code: str
    explanation: str


class Practice(BaseModel):
    title: str
    description: str
    steps: list[str] = Field(min_length=1)


class Lesson(BaseModel):
    title: str
    summary: str
    key_points: list[str] = Field(min_length=3, max_length=5)
    snippets: list[Snippet] = Field(min_length=1, max_length=2)
    practice: Practice

    @field_validator("summary")
    @classmethod
    def _summary_length(cls, v: str) -> str:
        n = len(v.split())
        if not 100 <= n <= 350:  # prompt asks 150-250; tolerate some drift rather than discard a good lesson
            raise ValueError(f"summary has {n} words, expected 150-250")
        return v


def template_lesson(concept_id: str) -> dict:
    """Offline lesson built from the concept name only (mock mode and fallback)."""
    name = graph.concept_name(concept_id)
    summary = (f"This module introduces {name}. Start by reading the key points below, then watch a short tutorial "
               f"video on {name} and try the practice task. Focus on understanding why each idea exists, not just "
               "how to type it. ") * 4
    return {
        "title": name,
        "summary": summary.strip(),
        "key_points": [f"What {name} is and the problem it solves.",
                       f"The core syntax and building blocks of {name}.",
                       f"Common mistakes with {name} and how to debug them."],
        "snippets": [{"language": "text", "title": f"{name}: your notes",
                      "code": f"// Write a minimal example of {name} here",
                      "explanation": "Writing the smallest working example is the fastest way to learn."}],
        "practice": {"title": f"Practice: {name}",
                     "description": f"Build a tiny example that uses {name}.",
                     "steps": ["Read the key points.", "Watch one tutorial video.",
                               "Write and run a minimal example.", "Take the module test."]},
    }


def load_providers(path: Path = PROVIDERS_FILE) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def _attempts(providers: list[dict]) -> list[dict]:
    """One entry per (provider, model): `model` first, then `fallback_models`, provider by provider."""
    return [{**p, "model": m, "slot": f"{p['name']}/{m}"}
            for p in providers for m in [p["model"], *p.get("fallback_models", [])]]


def parse_json(text: str) -> dict:
    """Tolerant JSON parse: strips ``` fences and surrounding prose."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1] if start >= 0 else text)


class _Unavailable(Exception):
    """429 / 5xx / timeout / network: put the provider in cooldown."""


def _call(client: httpx.Client, p: dict, key: str, messages: list[dict], sleep, clock, timeout: float,
          temperature: float = 0.4) -> tuple[str, dict]:
    wait = float(p.get("min_interval", MIN_GAP_S)) - (clock() - _last_call.get(p["name"], float("-inf")))
    if wait > 0:
        sleep(wait)
    _last_call[p["name"]] = clock()
    try:
        r = client.post(f"{p['base_url'].rstrip('/')}/chat/completions", timeout=timeout,
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": p["model"], "messages": messages, "temperature": temperature,
                              "response_format": {"type": "json_object"}})
    except httpx.HTTPError as e:
        raise _Unavailable(type(e).__name__) from e
    if r.status_code == 429 or r.status_code >= 500:
        raise _Unavailable(str(r.status_code))
    r.raise_for_status()
    body = r.json()
    return body["choices"][0]["message"]["content"], body.get("usage") or {}


def generate_lesson(concept_id: str, providers: list[dict] | None = None, client: httpx.Client | None = None,
                    sleep=time.sleep, clock=time.monotonic, budget_s: float = LESSON_BUDGET_S) -> tuple[dict, str]:
    """Try providers in order (task `lesson`); returns (lesson, served_by). All fail / budget used up ->
    (template, 'template')."""
    from app.llm import router
    user = f"Concept: {graph.concept_name(concept_id)}\nLevel: beginner\nShape: {SHAPE}"
    res = router.generate("lesson", router.messages(SYSTEM_PROMPT, user), Lesson, mode="live", providers=providers,
                          client=client, sleep=sleep, clock=clock, budget_s=budget_s, agent="lesson",
                          fallback=lambda: template_lesson(concept_id))
    return res.data, res.source


def complete_json(system: str, user: str, model: type[BaseModel], providers: list[dict] | None = None,
                  client: httpx.Client | None = None, sleep=time.sleep, clock=time.monotonic,
                  budget_s: float = LESSON_BUDGET_S, temperature: float = 0.4,
                  meta: dict | None = None) -> tuple[dict | None, str]:
    """Ask providers in order for JSON valid against `model`. Returns (data, provider) or (None, 'template').
    A client created here is always closed; a passed-in client belongs to the caller. `meta` (optional, filled in):
    model, tokens_in, tokens_out of the successful call, or error = a short code (never a provider's message)."""
    providers = load_providers() if providers is None else providers
    meta = {} if meta is None else meta
    if not any(os.getenv(p["key_env"]) for p in providers):
        meta["error"] = "no_provider"
        return None, "template"  # no keys at all: no network, no client
    if client is None:
        with httpx.Client() as own:
            return _complete(system, user, model, providers, own, sleep, clock, budget_s, temperature, meta)
    return _complete(system, user, model, providers, client, sleep, clock, budget_s, temperature, meta)


def _complete(system: str, user: str, model: type[BaseModel], providers: list[dict], client: httpx.Client, sleep,
              clock, budget_s: float, temperature: float, meta: dict) -> tuple[dict | None, str]:
    meta["error"] = "all_failed"
    deadline = clock() + budget_s
    for p in _attempts(providers):
        key = os.getenv(p["key_env"], "")
        if not key or _cooldown_until.get(p["slot"], 0) > clock():
            continue
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        try:
            for _ in range(2):  # first try + one repair
                remaining = deadline - clock()
                if remaining <= 0:
                    log.warning("LLM budget of %ss used up; using the fallback", budget_s)
                    meta["error"] = "budget"
                    return None, "template"
                text, usage = _call(client, p, key, messages, sleep, clock, min(TIMEOUT_S, remaining), temperature)
                meta["tokens_in"] = meta.get("tokens_in", 0) + int(usage.get("prompt_tokens") or 0)
                meta["tokens_out"] = meta.get("tokens_out", 0) + int(usage.get("completion_tokens") or 0)
                try:
                    data = model.model_validate(parse_json(text)).model_dump()
                    meta.update(model=p["model"], error=None)
                    return data, p["name"]
                except (ValueError, ValidationError) as e:
                    messages += [{"role": "assistant", "content": text},
                                 {"role": "user", "content": f"Invalid output: {str(e)[:500]}. Return ONLY corrected JSON."}]
            log.warning("%s returned invalid %s twice", p["slot"], model.__name__)
        except _Unavailable as e:
            log.warning("%s unavailable (%s); cooling down", p["slot"], e)
            _cooldown_until[p["slot"]] = clock() + COOLDOWN_S
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            log.warning("%s failed (%s)", p["slot"], type(e).__name__)
    return None, "template"


def get_lesson(db: Session, concept_id: str, mode: str | None = None) -> tuple[dict, str]:
    """Cached lesson for a concept. Only real LLM lessons are cached, so a later live run can replace templates."""
    cached = db.get(ModuleContent, concept_id)
    if cached:
        return cached.content, cached.served_by
    if (mode or config.LLM_MODE) != "live":
        return template_lesson(concept_id), "mock"
    from app.llm import router
    try:
        with router.log_to(db):
            lesson, served_by = generate_lesson(concept_id)
    except Exception:  # never surface raw LLM errors
        log.exception("lesson generation crashed")
        db.commit()  # keep the agent_runs row
        return template_lesson(concept_id), "template"
    if served_by != "template":
        db.add(ModuleContent(concept_id=concept_id, content=lesson, served_by=served_by))
    db.commit()  # the cached lesson (if any) and the agent_runs row
    return lesson, served_by
