"""Opt-in live smoke test (FULL_SPEC section 12): one real router call per provider that has a key in .env.

Run manually from backend/: `..\\.venv\\Scripts\\python -m pytest -m live -q`. Excluded from plain pytest and test_all.py.
Sends only a fixed tiny prompt (no learner data). Never prints keys.
"""
import os

import pytest
from sqlalchemy import select

from app import llm, planner
from app.llm import router
from app.models import AgentRun

pytestmark = pytest.mark.live
PROMPT = ("The learner failed the test of: Fetch API\nPrerequisites they could review:\n"
          "- js_async: Promises & async/await (requires: js_functions)\n"
          "Pick 1-3 of these to review before a retry, most important first; [] if a retry alone is enough.\n"
          'Shape: {"review": [concept_id, ...]}')


@pytest.mark.parametrize("provider", llm.load_providers(), ids=lambda p: p["name"])
def test_provider_answers_through_the_router(db, provider):
    if not os.getenv(provider["key_env"]):
        pytest.skip(f"{provider['key_env']} not set")
    llm._cooldown_until.clear()
    res = router.generate("path_review", router.messages(planner.SYSTEM, PROMPT), planner.ReviewPick, mode="live",
                          providers=[provider], budget_s=60, db=db)
    [run] = db.scalars(select(AgentRun)).all()
    assert res.source == provider["name"] and res.from_llm, f"{provider['name']} failed: {run.error}"
    assert run.ok and run.model and run.latency_ms > 0
    print(f"{provider['name']}: {run.model}, {run.latency_ms} ms, tokens {run.tokens_in}/{run.tokens_out}, "
          f"review={res.data['review']}")
