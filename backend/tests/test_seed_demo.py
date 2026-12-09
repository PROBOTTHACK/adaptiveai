"""M8b: `scripts/seed_demo.py --behind` seeds demo F (a roadmap behind for a week -> re-plan offered). Mock mode, a
temporary database."""
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.agents import monitor, replanner
from app.models import Goal

ROOT = Path(__file__).resolve().parents[2]


def test_seed_behind_offers_a_replan(tmp_path):
    url = f"sqlite:///{(tmp_path / 'seed.db').as_posix()}"
    env = {**os.environ, "DATABASE_URL": url, "LLM_MODE": "mock", "SEARCH_PROVIDER": "sample",
           "LLM_TRACE_FILE": str(tmp_path / "trace.jsonl"), "LEARNED_DIR": str(tmp_path / "learned")}
    for _ in range(2):  # the second run finds everything and changes nothing
        out = subprocess.run([sys.executable, str(ROOT / "scripts" / "seed_demo.py"), "--behind"], env=env,
                             capture_output=True, text=True, timeout=120)
        assert out.returncode == 0, out.stderr[-2000:]
    assert "already has the behind roadmap" in out.stdout
    with Session(create_engine(url)) as db:
        [goal] = db.scalars(select(Goal).where(Goal.kind == "roadmap"))
        numbers = monitor.measure(db, goal, monitor.today())
        assert numbers["pace"]["status"] == "behind" and numbers["pace"]["behind_days"] >= 7
        offer = replanner.offer(db, goal, numbers, monitor.today())
        assert offer is not None and offer["dropped"]
