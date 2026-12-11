"""Settings and engine constants. Env comes from the repo-root `.env` (tiny loader, no extra dependency)."""
import os
from pathlib import Path

import yaml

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
# Budget guard (FULL_SPEC section 9): LLM calls per goal per UTC day; above it the deterministic fallback is used.
GOAL_DAILY_LLM_CALLS = int(os.getenv("GOAL_DAILY_LLM_CALLS", "60"))
# M10b: LLM calls per UTC day for filling a new role pack's questions in the background (not any learner's budget)
PACK_PREWARM_DAILY = int(os.getenv("PACK_PREWARM_DAILY", "40"))
# LLM trace (llm/trace.py): one JSON line per provider request with prompts and responses; local dev aid.
LLM_TRACE = os.getenv("LLM_TRACE", "1").strip().lower() not in ("0", "false", "no", "off", "")
LLM_TRACE_FILE = os.getenv("LLM_TRACE_FILE", str(ROOT / "backend" / "logs" / "llm_trace.jsonl"))
# Role packs (role_packs.py): what the AI designed for roles without a hand-written template, saved and reused.
LEARNED_DIR = os.getenv("LEARNED_DIR", str(ROOT / "backend" / "learned"))
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")  # optional frontend origin for absolute verify links (SPEC section 10)

# Deployment + accounts. APP_ENV=production turns on secure cookies, hides /docs and checks the setup at start.
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
PRODUCTION = APP_ENV == "production"


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    return default if raw is None or not raw.strip() else raw.strip().lower() in ("1", "true", "yes", "on")


COOKIE_SECURE = _flag("COOKIE_SECURE", PRODUCTION)  # HTTPS-only session cookie (needs TLS in front of the app)
SESSION_DAYS = int(os.getenv("SESSION_DAYS", "30"))
# Emails allowed to see app-wide AI usage (comma separated, case ignored)
# Other origins allowed to call the API with cookies (comma separated); empty = same origin only (the default deploy)
ALLOWED_ORIGINS = {o.strip().rstrip("/") for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()}
# Directory of the built frontend (frontend/dist) to serve from the API; empty in development (Vite serves it)
SERVE_FRONTEND = os.getenv("SERVE_FRONTEND", "").strip()
ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}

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
# M8a Path Controller (FULL_SPEC section 6) for roadmap topics
REMEDIAL_WEAK_BELOW = 0.5   # a subtopic below this after a failed topic test is a gap
NEAR_MISS = 0.6             # a failed topic test at or above this, with nothing weak, is a near miss: plain retry
BRANCH_TEST_SIZE = 4        # questions in a remedial item test (at least 3)
BRANCH_MAX_NEW = 2          # AI may propose at most this many new micro-concepts
BRANCH_STRUGGLE_TRIES = 3   # failed tries on one remedial item before it is flagged as struggling
BRANCH_LESSON_MINUTES = 20
# M8b Learner Monitor (FULL_SPEC 6.6) and re-plan (6.7)
PACE_AHEAD = 1.15           # pace ratio at or above: ahead
PACE_ON_TRACK = 0.85        # at or above: on track; below: behind
PACE_MIN_PLANNED_HOURS = 1  # before this many planned hours the learner counts as on track
STRUGGLING = 0.6            # struggle score at or above: struggling
RETENTION_DAYS = 30         # days after which a finished topic's retention risk is 1.0 (skipped: x1.5)
IDLE_DAYS = 3               # no activity for this many days: an idle event
REPLAN_BEHIND_DAYS = 7      # behind for this many days in a row: offer a re-plan
REPLAN_SNOOZE_DAYS = 7      # after "Not now", no new offer for this many days

# Pacing
HOURS_PER_ITEM = 2

# Personalisation (live mode only; every LLM proposal is validated, with a deterministic fallback)
LEVELS = ("beginner", "intermediate", "advanced")
# LLM budgets live in backend/llm_tasks.yaml (router task profiles); read here for code that needs the numbers.
TASK_PROFILES = yaml.safe_load((Path(__file__).resolve().parents[1] / "llm_tasks.yaml").read_text(encoding="utf-8"))["tasks"]
PLAN_BUDGET_S = float(TASK_PROFILES["path_plan"]["budget_s"])  # path proposal at diagnostic submit (synchronous)
REVIEW_BUDGET_S = float(TASK_PROFILES["path_review"]["budget_s"])  # inside test submit: well under the client's 20s timeout
QUESTION_BUDGET_S = float(TASK_PROFILES["question_generate"]["budget_s"])  # pool generation (background task)
QUESTION_POOL_SIZE = 10
