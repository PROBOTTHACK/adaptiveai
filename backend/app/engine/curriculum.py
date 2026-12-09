"""Curriculum validation and the goal heuristics (FULL_SPEC sections 2.2 and 5). Pure Python: no LLM, no DB.

`validate_curriculum` turns any plan (role template or LLM proposal) into a schedulable roadmap sized to the learner's
time, or raises ValueError when the plan cannot be trusted (too few nodes, duplicate keys, unknown prerequisites, bad
values). Cycles are repaired by dropping the weakest edge. When the goal does not fit the time, it says so honestly.
"""
import math
import re
from datetime import date, timedelta

from app import role_templates
from app.engine.graph import Graph
from app.engine.graph_store import PRIORITIES, check_plan

MIN_NODES, MAX_NODES = 6, 24
BUDGET_SHARE = 0.85      # must_have hours may use at most this share of the learner's time
MIN_SCALE = 0.6          # est_hours are never cut below this share of the estimate
TITLE_MAX, SUMMARY_MAX, KEY_MAX, SUBTOPICS_MAX = 80, 300, 60, 8
DEFAULT_WEEKS, MAX_WEEKS = 12, 104
KINDS = ("topic", "project")
URL_RE = re.compile(r"(https?://\S+|www\.\S+)", re.I)
_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
DURATION_RE = re.compile(r"\b(\d+(?:\.\d+)?|" + "|".join(_WORDS) + r")\s*-?\s*(years?|yrs?|months?|mos?|weeks?|wks?|days?)\b",
                         re.I)
_UNIT_WEEKS = {"y": 52.0, "m": 52 / 12, "w": 1.0, "d": 1 / 7}
_LEAD_RE = re.compile(r"^\s*(i\s+(want|would\s+like|plan|need)\s+to\s+(be(come)?|learn|get\s+into)|"
                      r"become|be|learn|get\s+into)\s+(an?\s+)?", re.I)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:KEY_MAX].strip("_")


# --- goal parsing (heuristic fallback of the goal_parse task) ---

def horizon_from_text(text: str) -> int | None:
    """Weeks named in the goal text ("in 3 months" -> 13), or None."""
    m = DURATION_RE.search(text or "")
    if not m:
        return None
    raw, unit = m.group(1).lower(), m.group(2).lower()
    n = _WORDS[raw] if raw in _WORDS else float(raw)
    weeks = n * _UNIT_WEEKS["m" if unit.startswith("mo") else unit[0]]
    return min(MAX_WEEKS, max(1, round(weeks)))


def role_from_text(text: str) -> str:
    """Best-effort role name from free text: drops "I want to become a", durations and punctuation."""
    t = DURATION_RE.sub("", text or "")
    t = re.sub(r"\b(in|within|by|over|for)\s*$", "", _LEAD_RE.sub("", t).strip(" .,!?"), flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" .,!?")
    return t[:1].upper() + t[1:60] if t else "Your goal"


def parse_goal_heuristic(text: str, deadline: date | None = None, today: date | None = None) -> dict:
    """{role, template, horizon_weeks, horizon_from, deadline}. The deadline field wins over a duration in the text;
    neither -> DEFAULT_WEEKS."""
    today = today or date.today()
    template = role_templates.match_role(text)
    if deadline is not None:
        if deadline <= today:
            raise ValueError("the deadline must be in the future")
        weeks, source = min(MAX_WEEKS, max(1, math.ceil((deadline - today).days / 7))), "deadline"
    elif (weeks := horizon_from_text(text)) is not None:
        source = "text"
    else:
        weeks, source = DEFAULT_WEEKS, "default"
    role = role_templates.role_templates()[template]["role"] if template else role_from_text(text)
    return {"role": role, "template": template, "horizon_weeks": weeks, "horizon_from": source,
            "deadline": (deadline or today + timedelta(weeks=weeks)).isoformat()}


# --- validation ---

def _evidence(n: dict) -> float:
    try:
        return float((n.get("evidence") or {}).get("mentioned_in", 0))
    except (TypeError, ValueError):
        return 0.0


def _clean_nodes(raw: list) -> dict[str, dict]:
    if len(raw) < MIN_NODES:
        raise ValueError(f"a roadmap needs at least {MIN_NODES} topics, got {len(raw)}")
    nodes: dict[str, dict] = {}
    alias: dict[str, str] = {}
    for n in raw:
        if not isinstance(n, dict):
            raise ValueError("every node must be an object")
        key = slugify(n.get("key") or "") or slugify(n.get("title") or "")
        if not key:
            raise ValueError("every node needs a key or title")
        if key in nodes:
            raise ValueError(f"duplicate node key {key}")
        title = re.sub(r"\s+", " ", URL_RE.sub("", str(n.get("title") or ""))).strip(" -:") or key.replace("_", " ").title()
        try:
            hours = float(n.get("est_hours", 0))
        except (TypeError, ValueError):
            raise ValueError(f"{key}: est_hours must be a number") from None
        if not 0 < hours <= 200:
            raise ValueError(f"{key}: est_hours must be between 0 and 200")
        priority, kind = n.get("priority", "must_have"), n.get("kind", "topic")
        if priority not in PRIORITIES or kind not in KINDS:
            raise ValueError(f"{key}: bad priority or kind")
        subs = list(dict.fromkeys(str(s).strip()[:120] for s in n.get("subtopics") or [] if str(s).strip()))
        subs = [s for i, s in enumerate(subs) if s.lower() not in {x.lower() for x in subs[:i]}][:SUBTOPICS_MAX]
        nodes[key] = {"key": key, "title": title[:TITLE_MAX].strip(), "summary": str(n.get("summary") or "")[:SUMMARY_MAX],
                      "prereqs": list(n.get("prereqs") or []), "est_hours": round(hours * 2) / 2 or 0.5,
                      "priority": priority, "kind": kind, "subtopics": subs, "evidence": n.get("evidence") or {}}
        alias[str(n.get("key") or "")] = key
    for k, n in nodes.items():
        resolved = []
        for p in n["prereqs"]:
            target = alias.get(str(p)) or (slugify(p) if slugify(p) in nodes else None)
            if target is None:
                raise ValueError(f"{k}: unknown prerequisite {p}")
            if target != k and target not in resolved:
                resolved.append(target)
        n["prereqs"] = resolved
    return nodes


def _find_cycle(nodes: dict[str, dict]) -> list[tuple[str, str]] | None:
    """Edges (node, prereq) of one cycle, or None."""
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(k: str):
        state[k] = 1
        stack.append(k)
        for p in nodes[k]["prereqs"]:
            if state.get(p) == 1:
                cyc = stack[stack.index(p):] + [p]
                return [(cyc[i], cyc[i + 1]) for i in range(len(cyc) - 1)]
            if p not in state and (found := visit(p)):
                return found
        stack.pop()
        state[k] = 2
        return None

    for k in nodes:
        if k not in state and (found := visit(k)):
            return found
    return None


def _break_cycles(nodes: dict[str, dict], report: dict) -> None:
    """Drop the weakest edge of each cycle: lowest evidence for the prerequisite, then the last declared edge."""
    index = {k: i for i, k in enumerate(nodes)}
    while cycle := _find_cycle(nodes):
        node, prereq = min(cycle, key=lambda e: (_evidence(nodes[e[1]]),
                                                 -(index[e[0]] * 100 + nodes[e[0]]["prereqs"].index(e[1]))))
        nodes[node]["prereqs"].remove(prereq)
        report["dropped_edges"].append(f"{node} -> {prereq}")


def _order(nodes: dict[str, dict]) -> list[str]:
    """Topological order; projects as late as their dependents allow."""
    keys = [k for k in nodes if nodes[k]["kind"] != "project"] + [k for k in nodes if nodes[k]["kind"] == "project"]
    g = Graph({k: {"id": k, "name": nodes[k]["title"], "prereqs": nodes[k]["prereqs"]} for k in keys})
    return g.topo_order(keys)


def _dependents(nodes: dict[str, dict], k: str, must_only: bool = False) -> bool:
    return any(k in n["prereqs"] and (not must_only or n["priority"] == "must_have") for n in nodes.values())


def _pick(nodes: dict[str, dict], order: list[str], candidates: list[str]) -> str:
    """Lowest evidence first, then the latest in the roadmap."""
    return min(candidates, key=lambda k: (_evidence(nodes[k]), -order.index(k)))


def _hours(nodes: dict[str, dict], priority: str | None = None) -> float:
    return sum(n["est_hours"] for n in nodes.values() if priority is None or n["priority"] == priority)


def _drop(nodes: dict[str, dict], order: list[str], report: dict, allow_must: bool = False) -> bool:
    """Remove one leaf node that nothing depends on (optional first). False if there is none."""
    leaves = [k for k in order if k in nodes and nodes[k]["kind"] != "project" and not _dependents(nodes, k)]
    pool = [k for k in leaves if nodes[k]["priority"] == "nice_to_have"] or (leaves if allow_must else [])
    if not pool:
        return False
    k = _pick(nodes, order, pool)
    if nodes[k]["priority"] == "must_have":
        report["core_dropped"] = True
    report["dropped"].append(nodes.pop(k)["title"])
    return True


def _fit_budget(nodes: dict[str, dict], order: list[str], weeks: int, hours: float, report: dict) -> None:
    budget, capacity = BUDGET_SHARE * weeks * hours, weeks * hours
    if _hours(nodes, "must_have") > budget:
        scale = max(MIN_SCALE, budget / _hours(nodes, "must_have"))
        for n in nodes.values():
            n["est_hours"] = max(0.5, round(n["est_hours"] * scale * 2) / 2)
        report["scale"] = round(scale, 2)
    while _hours(nodes, "must_have") > budget:
        pool = [k for k in order if k in nodes and nodes[k]["priority"] == "must_have" and nodes[k]["kind"] != "project"
                and not _dependents(nodes, k, must_only=True)]
        if not pool:
            report["core_too_big"] = True
            break
        k = _pick(nodes, order, pool)
        nodes[k]["priority"] = "nice_to_have"
        report["demoted"].append(nodes[k]["title"])
    while _hours(nodes) > capacity and _drop(nodes, order, report):
        pass


def _schedule(nodes: dict[str, dict], order: list[str], hours: float) -> int:
    """Greedy week fill in roadmap order (<= weekly hours per week); a project starts on a fresh week."""
    week, used, eps = 1, 0.0, 1e-9
    for k in [k for k in order if k in nodes]:
        n = nodes[k]
        if n["kind"] == "project" and used > eps:
            week, used = week + 1, 0.0
        start, remaining = week, n["est_hours"]
        while True:
            take = min(remaining, hours - used)
            used, remaining = used + take, remaining - take
            if remaining <= eps:
                break
            week, used = week + 1, 0.0
        n["week_start"], n["week_end"] = start, week
        if used >= hours - eps:
            week, used = week + 1, 0.0
    return max((n["week_end"] for n in nodes.values()), default=0)


def _capstone(nodes: dict[str, dict], role: str) -> dict:
    sinks = [k for k, n in nodes.items() if n["priority"] == "must_have" and not _dependents(nodes, k)]
    return {"key": "capstone_project" if "capstone_project" not in nodes else "capstone_project_2",
            "title": "Capstone project", "summary": f"Build and present a portfolio project that shows you can work as a "
            f"{role}."[:SUMMARY_MAX], "prereqs": sinks[:6], "est_hours": 10.0, "priority": "must_have",
            "kind": "project", "subtopics": ["Plan the scope", "Build it", "Present it"], "evidence": {}}


def validate_curriculum(plan: dict, horizon_weeks: int, weekly_hours: float,
                        job_ready: bool = True) -> tuple[dict, dict]:
    """FULL_SPEC section 5. Returns (plan with week_start/week_end per node, in roadmap order, + warnings, report).
    report = {fits, scale, demoted, dropped, dropped_edges, notes, warnings, ends_week, needed_hours, available_hours}.
    Raises ValueError for a plan that cannot be used."""
    if not 1 <= int(horizon_weeks) <= MAX_WEEKS or not 0 < float(weekly_hours) <= 80:
        raise ValueError("horizon or weekly hours out of range")
    weeks, hours = int(horizon_weeks), float(weekly_hours)
    role = str(plan.get("role") or "").strip()[:120] or "Your goal"
    report = {"fits": True, "scale": 1.0, "demoted": [], "dropped": [], "dropped_edges": [], "notes": [],
              "warnings": [], "ends_week": 0, "available_hours": round(weeks * hours)}
    nodes = _clean_nodes(list(plan.get("nodes") or []))
    if not any(n["priority"] == "must_have" for n in nodes.values()):
        raise ValueError("plan has no must_have node")
    _break_cycles(nodes, report)
    if job_ready and not any(n["kind"] == "project" for n in nodes.values()):
        cap = _capstone(nodes, role)
        nodes[cap["key"]] = cap
        report["notes"].append("Added a capstone project.")
    report["needed_hours"] = round(_hours(nodes))
    order = _order(nodes)
    _fit_budget(nodes, order, weeks, hours, report)
    limit = min(MAX_NODES, max(MIN_NODES, 2 * weeks))
    while len(nodes) > limit and _drop(nodes, order, report, allow_must=True):
        pass
    while (ends := _schedule(nodes, order, hours)) > weeks and _drop(nodes, order, report):
        pass  # optional topics make way for the deadline (week boundaries can push past the hour count)
    report["ends_week"] = ends
    report["demoted"] = [t for t in report["demoted"] if t not in report["dropped"]]
    projects = [n for n in nodes.values() if n["kind"] == "project"]
    if job_ready and not any(n["week_end"] >= math.ceil(0.75 * ends) for n in projects):
        report["notes"].append("No project in the last quarter of the schedule.")
    report["fits"] = report["scale"] == 1.0 and not report["demoted"] and not report.get("core_dropped")
    report["warnings"] = _warnings(role, weeks, hours, report)
    out = {"role": role, "rationale": _rationale(plan, nodes, report),
           "warnings": report["warnings"], "nodes": [nodes[k] for k in order if k in nodes]}
    check_plan(out)
    return out, report


def _names(titles: list[str]) -> str:
    return ", ".join(titles[:6]) + (f" and {len(titles) - 6} more" if len(titles) > 6 else "")


def _warnings(role: str, weeks: int, hours: float, r: dict) -> list[str]:
    out = []
    if not r["fits"]:
        head = (f"{role} in {weeks} week{'s' * (weeks != 1)} at {hours:g} h/week isn't realistic: the full roadmap "
                f"takes about {r['needed_hours']} hours and you have about {r['available_hours']}.")
        if r.get("core_too_big"):
            head += " Even the core topics don't fit; a later deadline or more hours per week would help."
        else:
            head += f" Here's the part that fits, ending in week {r['ends_week']}."
        out.append(head)
        if r["scale"] < 1:
            out.append(f"Time per topic is cut to {round(r['scale'] * 100)}% of the usual estimate.")
        if r["demoted"]:
            out.append(f"Now optional: {_names(r['demoted'])}.")
    if r["dropped"]:
        out.append(f"Left out to fit your time: {_names(r['dropped'])}.")
    if r["ends_week"] > weeks:
        out.append(f"This roadmap runs to week {r['ends_week']}, past your {weeks}-week deadline.")
    return out


def _rationale(plan: dict, nodes: dict[str, dict], r: dict) -> str:
    base = str(plan.get("rationale") or "").strip()
    must = sum(1 for n in nodes.values() if n["priority"] == "must_have")
    text = f"{base} {len(nodes)} topics ({must} core) in prerequisite order over {r['ends_week']} weeks.".strip()
    if r["dropped_edges"]:
        text += f" Removed circular prerequisites: {', '.join(r['dropped_edges'])}."
    return " ".join([text, *r["notes"]])[:2000]
