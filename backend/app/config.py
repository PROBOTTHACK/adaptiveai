"""Settings and engine constants. Env comes from the repo-root `.env` (tiny loader, no extra dependency)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(__file__).resolve().parent / "data"


def _load_env(path: Path) -> None:
    """Read KEY=VALUE lines (ignoring comments) into os.environ without overriding existing vars."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_env(ROOT / ".env")

LLM_MODE = os.getenv("LLM_MODE", "mock")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./adaptiveai.db")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")  # optional frontend origin for absolute verify links (SPEC section 10)

# Grading (SPEC section 3)
PASS_OVERALL = 0.7        # overall score needed to pass
MIN_CONCEPT_SCORE = 0.5   # no concept may score below this; a prereq below it is a gap candidate
MASTERY_SCORE = 0.7       # concept score that marks a concept mastered on pass

# Test composition
TEST_SIZE = 5
OWN_QUESTIONS = 3
MAX_PREREQS_IN_TEST = 2   # 1 question each

# Branching
MAX_DEPTH = 2
MAX_BRANCH_ITEMS = 3

# Pacing
HOURS_PER_ITEM = 2

# Personalisation (live mode only; every LLM proposal is validated, with a deterministic fallback)
LEVELS = ("beginner", "intermediate", "advanced")
PLAN_BUDGET_S = 45.0       # path proposal at diagnostic submit (synchronous; no client timeout there)
REVIEW_BUDGET_S = 12.0     # review pick inside test submit: must stay well under the client's 20s submit timeout
QUESTION_BUDGET_S = 90.0   # question pool generation (runs as a background task after the module request)
QUESTION_POOL_SIZE = 10
