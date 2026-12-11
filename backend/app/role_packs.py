"""Role packs: what the AI designed for a role without a hand-written template, saved in the same JSON formats as
`app/data/` and reused, so the next learner with that role gets it from here instead of regenerating it.

    backend/learned/<name>/template.json   role-template format (data/role_templates): role, aliases, nodes
    backend/learned/<name>/bank.json       node-bank format (data/node_banks): {"nodes": {node_key: [questions]}}
    backend/learned/<name>/sources.json    sample-source format (data/web_samples): {"sources": [{url, title, content}]}

Lookup order everywhere: hand-written `app/data` -> role pack -> generate (live) / placeholder (mock).
- A pack is created when a live `skill_synthesis` plan for a new role has passed `validate_curriculum`: the AI's
  topics (before this learner's fit, so others get their own) and the web sources it was built from.
- The bank grows when a live `build_questions` job stores a pool for a `learned:` roadmap (lint + blind check by a
  second provider passed); questions are appended, deduplicated by their stem.
- Only role-level content is stored: never goal text, profile, the AI's note to the first learner, names or ids.
  Answer keys stay on the server (rule 6 unchanged). Files are written atomically; a template is never overwritten
  (`scripts/role_packs.py --delete <name>` forces a fresh design); a broken pack is skipped with a warning.
Runtime data, not source code: `config.LEARNED_DIR` is gitignored. A good pack can be promoted into `app/data/` by
copying its files (template -> role_templates/<name>.json, bank -> node_banks/<name>.json, sources -> web_samples).
"""
import json
import logging
import os
import re
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from app import config
from app.engine.curriculum import MAX_WEEKS, slugify, validate_curriculum

log = logging.getLogger(__name__)
NODE_FIELDS = ("key", "title", "summary", "prereqs", "est_hours", "priority", "kind", "subtopics")
QUESTION_FIELDS = ("id", "subtopic", "question", "options", "correct_index", "explanation", "difficulty")
SOURCE_FIELDS = ("url", "title", "content")
NAME_CHARS = 30  # goals.cluster_id is 40 characters: "learned:" + name
_STOP = {"a", "an", "the", "of", "and", "junior", "senior", "entry", "level", "professional", "role"}
_lock = threading.Lock()


def folder() -> Path:
    return Path(config.LEARNED_DIR)


def role_key(role: str) -> str:
    """Matching key for a role name: lowercase words without filler, each cut to 5 letters, so "Data Science",
    "data scientist" and "Data Scientists" match and "Data Analyst" does not."""
    words = [w for w in re.findall(r"[a-z0-9+#]+", (role or "").lower()) if w not in _STOP]
    return " ".join(w[:5] for w in words)


def cluster_id(name: str) -> str:
    return f"learned:{name}"


def name_of(cluster: str | None) -> str | None:
    """Pack name from a goal's cluster_id / a curriculum source (`learned:<name>`), else None."""
    return cluster.split(":", 1)[1] if cluster and cluster.startswith("learned:") else None


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data: dict, replace: bool = True) -> bool:
    """Atomic write; with replace=False an existing file is left alone (returns False)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        if replace:
            os.replace(tmp, path)
            return True
        try:
            os.link(tmp, path)  # fails if the file exists: never overwrite
        except FileExistsError:
            return False
        except OSError:  # no hard links on this file system
            if path.exists():
                return False
            os.replace(tmp, path)
        return True
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _check(t: dict) -> None:
    """Raise ValueError for a template that could not build a roadmap."""
    if not isinstance(t, dict) or not t.get("name") or not t.get("role") or not isinstance(t.get("nodes"), list):
        raise ValueError("needs name, role and nodes")
    validate_curriculum({"role": t["role"], "nodes": t["nodes"]}, MAX_WEEKS, 40)


def _migrate_legacy() -> None:
    """Earlier builds saved `backend/learned_templates/<name>.json`: move each into a pack once."""
    legacy = folder().parent / "learned_templates"
    if not legacy.is_dir():
        return
    for f in legacy.glob("*.json"):
        target = folder() / f.stem[:NAME_CHARS] / "template.json"
        try:
            if not target.exists():
                t = _read(f)
                t["name"] = f.stem[:NAME_CHARS]
                _write(target, t, replace=False)
            f.unlink()
        except (OSError, ValueError):
            log.warning("could not migrate learned template %s", f.name, exc_info=True)
    try:
        legacy.rmdir()
    except OSError:
        pass


def load_all() -> dict[str, dict]:
    """Valid pack templates by name."""
    _migrate_legacy()
    out = {}
    if not folder().is_dir():
        return out
    for d in sorted(p for p in folder().iterdir() if p.is_dir()):
        try:
            t = _read(d / "template.json")
            t["name"] = d.name
            _check(t)
        except (OSError, ValueError, TypeError, KeyError) as e:
            log.warning("skipping role pack %s: %s", d.name, e)
            continue
        out[d.name] = t
    return out


def find(role: str) -> dict | None:
    """The pack template for `role` (by role key or a hand-added alias), or None."""
    key = role_key(role)
    if not key:
        return None
    for t in load_all().values():
        if key in {role_key(r) for r in [t["role"], *t.get("aliases", [])]}:
            return t
    return None


def plan_of(t: dict) -> dict:
    """A pack template as a plan for `validate_curriculum`."""
    return {"role": t["role"], "rationale": f"{t['role']} roadmap designed by AI for this role and reused.",
            "nodes": [dict(n) for n in t["nodes"]]}


def create(role: str, plan: dict, provider: str, sources: list[dict] | None = None) -> str | None:
    """Save a validated AI plan (and the sources it was built from) as a new pack. Returns its name, or None when a
    pack for the role exists or the plan is unusable."""
    name = slugify(role)[:NAME_CHARS].strip("_")
    if not name or not role_key(role) or find(role) is not None:
        return None
    nodes = [{k: n[k] for k in NODE_FIELDS if k in n} for n in plan.get("nodes", [])]
    data = {"name": name, "role": str(role).strip()[:120], "aliases": [], "job_ready": True, "nodes": nodes,
            "provider": provider, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "uses": 0}
    try:
        _check(data)
    except ValueError as e:
        log.warning("not saving a role pack for %s: %s", role, e)
        return None
    try:
        with _lock:
            if not _write(folder() / name / "template.json", data, replace=False):
                return None
            clean = [{k: str(s.get(k) or "")[:2000] for k in SOURCE_FIELDS} for s in sources or [] if s.get("url")]
            _write(folder() / name / "sources.json", {"sources": clean})
            _write(folder() / name / "bank.json", {"nodes": {}})
    except OSError:
        log.warning("could not save the role pack %s", name, exc_info=True)
        return None
    return name


def used(name: str) -> None:
    """Count a reuse. Never raises."""
    path = folder() / name / "template.json"
    try:
        with _lock:
            t = _read(path)
            t["uses"] = int(t.get("uses", 0)) + 1
            _write(path, t)
    except (OSError, ValueError, TypeError):
        log.warning("could not update the role pack %s", name, exc_info=True)


def bank(name: str | None) -> dict[str, list[dict]]:
    """{node_key: questions} of a pack ({} when none)."""
    if not name:
        return {}
    try:
        return dict(_read(folder() / name / "bank.json").get("nodes") or {})
    except (OSError, ValueError, AttributeError):
        return {}


def _stem(q: dict) -> str:
    return re.sub(r"\W+", " ", str(q.get("question", "")).lower()).strip()


def add_questions(name: str, node_key: str, questions: list[dict]) -> int:
    """Append verified questions to a pack's bank (dedupe by stem, ids kept unique). Returns how many were added."""
    if not (folder() / name / "template.json").exists():
        return 0
    with _lock:
        nodes = bank(name)
        have = nodes.get(node_key, [])
        stems, ids = {_stem(q) for q in have}, {q.get("id") for q in have}
        added = 0
        for q in questions:
            if not _stem(q) or _stem(q) in stems:
                continue
            q = {k: q[k] for k in QUESTION_FIELDS if k in q}
            n = len(have) + 1
            while f"{node_key}_p{n}" in ids:
                n += 1
            q["id"] = f"{node_key}_p{n}"
            have.append(q)
            stems.add(_stem(q))
            ids.add(q["id"])
            added += 1
        if added:
            nodes[node_key] = have
            try:
                _write(folder() / name / "bank.json", {"nodes": nodes})
            except OSError:
                log.warning("could not append questions to the role pack %s", name, exc_info=True)
                return 0
    return added


def sources(name: str | None) -> list[dict]:
    if not name:
        return []
    try:
        return list(_read(folder() / name / "sources.json").get("sources") or [])
    except (OSError, ValueError, AttributeError):
        return []


def delete(name: str) -> bool:
    path = folder() / slugify(name)
    if path.is_dir():
        shutil.rmtree(path)
        return True
    return False
