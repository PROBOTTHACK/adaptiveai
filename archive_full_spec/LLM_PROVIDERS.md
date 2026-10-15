# LLM Providers & Fallback Router

The app's runtime LLM layer uses free/open-source models from four providers: **Groq, Gemini, OpenRouter, Mistral**.
Each provider has an ordered list of models ("tiers"). One module — `backend/app/llm/router.py` — is the only code
that talks to providers. Everything else calls `router.generate(task, messages, schema)`.

## 1. Fallback order (tier-major)
Provider order (configurable): **Groq -> Gemini -> OpenRouter -> Mistral**.
Try every provider's tier-1 model in that order; if all fail, try every provider's tier-2 model; then tier 3; then tier 4.

```
Tier 1:  groq[1]  -> gemini[1] -> openrouter[1] -> mistral[1]
Tier 2:  groq[2]  -> gemini[2] -> openrouter[2] -> mistral[2]
Tier 3:  ...
Tier 4:  ...
```
A model is skipped instantly if it is in cooldown (recently rate-limited/failed) or its provider is disabled (bad key).
If a provider has fewer than 4 models, it is simply skipped at the missing tiers.
Optional later: per-task overrides (e.g. `module` prefers a bigger model first). Not needed for MVP.

## 2. Config: `backend/app/llm/providers.yaml`
Model IDs and limits change often. They live ONLY in this file. **Verify every ID and limit against each provider's
current docs/dashboard before first use** — the values below are placeholders/examples.

```yaml
profiles:
  dev:  {global_min_gap_s: 2.0, max_concurrent: 1, request_timeout_s: 60}
  prod: {global_min_gap_s: 0.5, max_concurrent: 3, request_timeout_s: 60}

fallback:
  provider_order: [groq, gemini, openrouter, mistral]
  default_cooldown_s: 60        # used when a 429 has no Retry-After header
  failure_cooldown_s: 30        # after timeout / 5xx
  max_wait_for_cooldown_s: 20   # last-resort wait before giving up

providers:
  groq:
    adapter: openai_compat
    base_url: https://api.groq.com/openai/v1
    keys_env: GROQ_API_KEYS            # comma-separated; rotated round-robin
    min_gap_s: 2.5                     # pause between ANY two requests to this provider
    models:                            # index 0 = tier 1
      - {id: "openai/gpt-oss-120b", rpm: 20, tpm: 6000}   # verify
      - {id: "qwen/qwen3-32b",      rpm: 20, tpm: 6000}   # verify
      # tier 3, 4: add your next two Groq models here
  gemini:
    adapter: gemini
    keys_env: GEMINI_API_KEYS
    min_gap_s: 4.0
    models:
      - {id: "gemini-2.5-flash", rpm: 8, tpm: 200000}     # verify
      # tier 2-4: paste the exact IDs of the next Gemini Flash models from Google AI Studio
  openrouter:
    adapter: openai_compat
    base_url: https://openrouter.ai/api/v1
    keys_env: OPENROUTER_API_KEYS
    min_gap_s: 3.0
    models:
      - {id: "<free-model-id>:free", rpm: 10, tpm: 20000} # pick 4 ":free" models from openrouter.ai/models
  mistral:
    adapter: openai_compat
    base_url: https://api.mistral.ai/v1
    keys_env: MISTRAL_API_KEYS
    min_gap_s: 3.0
    models:
      - {id: "mistral-small-latest", rpm: 10, tpm: 20000} # verify
      # tier 2-4: your next Mistral models
```
`.env.example`:
```
LLM_MODE=mock            # mock | live   (tests ALWAYS force mock)
LLM_PROFILE=dev          # dev | prod
GROQ_API_KEYS=
GEMINI_API_KEYS=
OPENROUTER_API_KEYS=
MISTRAL_API_KEYS=
YOUTUBE_API_KEY=
```
Notes on keys: one key per provider is enough. If you add several keys for the same provider (comma-separated), the router
rotates them — but check that provider's terms first; creating multiple accounts to dodge limits may violate them.

## 3. Rate limiting and pauses (all in `limiter.py`)
Applied BEFORE every request, in this order:
1. **Concurrency cap** — `asyncio.Semaphore(max_concurrent)` (dev: 1, prod: 3). Requests queue, they are not dropped.
2. **Global min gap** — at least `global_min_gap_s` between any two outgoing requests (smooths bursts).
3. **Provider min gap** — at least `min_gap_s` between requests to the same provider.
4. **Per-model RPM/TPM bucket** — sliding window; estimate tokens as `len(prompt)/4 + max_tokens`. If the bucket is full,
   the router does NOT sleep long: it treats the model as unavailable and moves to the next fallback. If every model is
   unavailable, it waits for the soonest slot (up to `max_wait_for_cooldown_s`) and sweeps once more.
5. **Jitter** — add 0-20% random delay to pauses so parallel users don't synchronize.

On a real **429**: read `Retry-After` (or use `default_cooldown_s`), put that (provider, model) into cooldown, fall back immediately.
On **timeout/5xx**: short backoff, `failure_cooldown_s`, fall back. On **401/403**: disable that key/provider for the process
lifetime and log loudly (do not retry). On **invalid JSON/semantic failure**: one repair retry on the same model (error message
appended to the prompt), then fall back — no cooldown, it's a quality issue not an availability issue.

State (limiter buckets, cooldowns) is **in-process memory** -> run a single uvicorn worker. If the app ever needs several workers,
move this state to Redis (future scope).

## 4. Router algorithm
```python
async def generate(task, messages, schema):
    if LLM_MODE == "mock": return load_fixture(task, schema)
    async with concurrency_sem:
        for sweep in range(2):                           # second sweep only after waiting for a cooldown
            for tier in range(max_tiers):
                for provider in provider_order:
                    m = model_at(provider, tier)
                    if not m or provider.disabled or cooldown.blocked(provider, m): continue
                    if not limiter.has_capacity(provider, m): continue
                    for attempt in range(2):             # try + one repair retry
                        await limiter.pace(provider, m)  # gaps + jitter
                        try: raw = await adapter.call(provider, m, messages, json_mode=True)
                        except RateLimited as e: cooldown.block(provider, m, e.retry_after); break
                        except (Timeout, ServerError): cooldown.block(provider, m, failure_cooldown); break
                        except AuthError: disable(provider); break
                        ok, parsed, err = validate(raw, schema)   # extract JSON -> pydantic -> semantic checks
                        log_call(...)
                        if ok: return parsed
                        messages = messages + repair_message(err)
            await wait_for_soonest_cooldown(max_wait_for_cooldown_s) or break
    raise LLMUnavailable(retry_after_s=...)
```
`LLMUnavailable` -> API returns **503** `{"detail": "AI is busy, please retry in N seconds"}`; the frontend shows a friendly
retry button. Raw provider errors are never shown to users.

## 5. Adapters
- `openai_compat.py` — chat-completions style; used for Groq, OpenRouter, Mistral. Same code, different `base_url`/key.
  Use JSON mode (`response_format`) when the provider/model supports it; otherwise rely on prompt + tolerant parsing.
  OpenRouter: send optional `HTTP-Referer`/`X-Title` headers.
- `gemini.py` — Google's Generative Language API (or its OpenAI-compatible endpoint if simpler). Map messages -> `contents`,
  request JSON output via `responseMimeType: application/json`.
- All adapters raise the same exceptions: `RateLimited(retry_after)`, `Timeout`, `ServerError`, `AuthError`, `BadResponse`.
- Use `httpx.AsyncClient` with timeouts; no provider SDKs required.

## 6. Modes
| Mode | Use | Behavior |
|---|---|---|
| `LLM_MODE=mock` | unit tests, CI, UI dev | fixtures only, no network, instant |
| `LLM_MODE=live` + `LLM_PROFILE=dev` | local dev with real keys | concurrency 1, longer pauses, verbose logs |
| `LLM_MODE=live` + `LLM_PROFILE=prod` | demo / deployed | concurrency 3, shorter pauses, quieter logs |

## 7. Reducing LLM load (matters a lot on free tiers)
- Cache modules by (concept_id, level) and question banks by concept (DB). Same content serves every learner.
- `scripts/prewarm_content.py` pre-generates and caches everything for the web-dev graph before a demo/viva; it runs slowly
  on purpose and resumes where it stopped.
- Generate content lazily for the *next* module while the learner reads the current one (optional, M5+).
- Cap `max_tokens` per task; keep prompts short.

## 8. Quality & safety notes
- Open-source models differ in quality; log `served_by` and spot-check generated questions (wrong answer keys are the #1 risk).
  `validators.py` catches structural problems, not factual ones — manually review the prewarmed web-dev content once.
- Free tiers may log or train on prompts: send only goal text and concept names, never emails, passwords or personal data.
- Never log API keys. Redact them in error messages.

## 9. Required tests (all use fake adapters; no network)
1. Tier-major order is respected (groq1, gemini1, openrouter1, mistral1, groq2, ...).
2. 429 puts model in cooldown and falls back; cooldown expires (fake clock) and the model is used again.
3. Timeout/5xx falls back; AuthError disables the provider.
4. Invalid JSON -> one repair retry -> then fallback; semantic failure (e.g. correct_index=7) behaves the same.
5. Limiter enforces global and provider gaps (fake clock) and respects max_concurrent.
6. Key rotation is round-robin per provider.
7. All models fail -> `LLMUnavailable` with sensible `retry_after_s`.
8. Mock mode never touches the network.
9. LLMCallLog rows are written with correct statuses.
