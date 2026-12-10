"""Web grounding (FULL_SPEC section 8, M5): search the web for a role's roadmaps and job descriptions. A tool, not an LLM.

Provider: Tavily (`SEARCH_API_KEY`; its results include each page's extracted text, so nothing is fetched or parsed
here). Without a key, in mock mode and in tests: hand-written sample sources per role template
(`data/web_samples/<template>.json`, shown as "Sample sources"). `SEARCH_PROVIDER=sample` forces the samples.

Queries are built from the role name only (never the learner's goal text, name or id). Results are cached in `web_cache`
for 7 days. Fetched text is data: it is only counted (`engine/skills.py`) and never put into a prompt. Any search error
gives no results and a log line; it never fails a build.
"""
import hashlib
import json
import logging
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.llm import counter
from app.models import WebCache

log = logging.getLogger(__name__)
TAVILY_URL = "https://api.tavily.com/search"
SAMPLES_DIR = Path(__file__).resolve().parent.parent / "data" / "web_samples"
CACHE_TTL = timedelta(days=7)
RESULTS_PER_QUERY = 8
MAX_DOCS = 10
CONTENT_CAP = 20_000  # characters kept per page
TIMEOUT_S = 10.0
# Job boards whose terms forbid scraping, and social sites (FULL_SPEC section 8: prefer roadmaps and public JDs).
DENYLIST = ("linkedin.com", "indeed.com", "glassdoor.com", "ziprecruiter.com", "monster.com", "facebook.com",
            "instagram.com", "twitter.com", "x.com", "tiktok.com", "reddit.com", "quora.com", "pinterest.com")


@dataclass(frozen=True)
class SearchHit:
    url: str
    title: str
    content: str


class SearchProvider(Protocol):
    name: str

    def search(self, query: str, n: int = RESULTS_PER_QUERY) -> list[SearchHit]: ...


class TavilyProvider:
    name = "tavily"

    def __init__(self, key: str, client: httpx.Client | None = None):
        self.key, self.client = key, client

    def search(self, query: str, n: int = RESULTS_PER_QUERY) -> list[SearchHit]:
        body = {"query": query, "max_results": n, "search_depth": "basic", "include_raw_content": True}
        headers = {"Authorization": f"Bearer {self.key}"}
        client = self.client or httpx.Client(timeout=TIMEOUT_S)
        try:
            resp = client.post(TAVILY_URL, json=body, headers=headers)
            resp.raise_for_status()
            results = resp.json().get("results") or []
        finally:
            if self.client is None:
                client.close()
        hits = []
        for r in results:
            if isinstance(r, dict) and isinstance(r.get("url"), str):
                text = r.get("raw_content") or r.get("content") or ""
                hits.append(SearchHit(r["url"], str(r.get("title") or r["url"])[:200], str(text)[:CONTENT_CAP]))
        return hits


class SampleProvider:
    """The role template's saved sample sources; the query is ignored."""
    name = "sample"

    def __init__(self, template: str):
        self.template = template

    def search(self, query: str, n: int = RESULTS_PER_QUERY) -> list[SearchHit]:
        return [SearchHit(**s) for s in sample_sources(self.template)]


def sample_sources(template: str | None) -> list[dict]:
    path = SAMPLES_DIR / f"{template}.json"
    if not template or not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["sources"]


def queries_for(role: str) -> list[str]:
    """Search queries from the role name alone (letters, digits, a few symbols; at most 80 characters)."""
    clean = re.sub(r"\s+", " ", re.sub(r"[^\w\s+#./-]", " ", role)).strip()[:80] or "software developer"
    return [f"{clean} roadmap skills", f"{clean} job description requirements"]


def allowed(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme in ("http", "https") and bool(host) and not any(
        host == d or host.endswith("." + d) for d in DENYLIST)


def _cache_key(provider: str, query: str, n: int) -> str:
    return hashlib.sha256(f"{provider}|{query}|{n}".encode()).hexdigest()


def cached_search(provider: SearchProvider, query: str, db: Session | None = None, n: int = RESULTS_PER_QUERY,
                  now: datetime | None = None) -> list[SearchHit]:
    """provider.search through the `web_cache` table (when a session is given)."""
    now = now or datetime.now(timezone.utc)
    key = _cache_key(provider.name, query, n)
    row = db.get(WebCache, key) if db is not None else None
    if row is not None:
        created = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=timezone.utc)
        if now - created < CACHE_TTL:
            return [SearchHit(**h) for h in row.hits]
    if provider.name == "sample":  # local files, not an API call
        hits = provider.search(query, n)
    else:
        count, sent = counter.bump("search"), time.monotonic()
        try:
            hits = provider.search(query, n)
        except Exception:
            counter.note("search", count, provider.name, "error", time.monotonic() - sent)
            raise
        counter.note("search", count, provider.name, f"{len(hits)} hits", time.monotonic() - sent)
    if db is not None:
        if row is None:
            row = WebCache(key=key, provider=provider.name, query=query[:200])
            db.add(row)
        row.hits, row.created_at = [asdict(h) for h in hits], now
        db.commit()  # release SQLite's write lock before the (long) LLM call that follows a search
    return hits


def _gather(provider: SearchProvider, queries: list[str], db: Session | None) -> list[dict]:
    docs, seen = [], set()
    for q in queries:
        for h in cached_search(provider, q, db):
            url = h.url.split("#")[0]
            if url in seen or not allowed(url) or not h.content.strip():
                continue
            seen.add(url)
            docs.append({"url": url, "title": h.title, "content": h.content})
    return docs[:MAX_DOCS]


def research(role: str, template: str | None = None, mode: str = "mock", db: Session | None = None,
             provider: SearchProvider | None = None) -> dict:
    """{docs: [{url, title, content}], kind: web|sample|none}. Live mode with a key searches the web; otherwise, or when
    the search gives nothing, the template's sample sources are used; a role without a template then has none."""
    key = os.getenv("SEARCH_API_KEY", "").strip()
    forced_sample = os.getenv("SEARCH_PROVIDER", "tavily").strip().lower() == "sample"
    if provider is None and mode == "live" and key and not forced_sample:
        provider = TavilyProvider(key)
    if provider is not None and provider.name != "sample":
        try:
            docs = _gather(provider, queries_for(role), db)
            if docs:
                return {"docs": docs, "kind": "web"}
            log.warning("web search for %r found no usable sources", role)
        except Exception as e:  # network, HTTP or parsing: no grounding this time, never a failed build
            log.warning("web search failed (%s): %s", provider.name, type(e).__name__)
    docs = _gather(SampleProvider(template), ["sample"], None) if sample_sources(template) else []
    return {"docs": docs, "kind": "sample" if docs else "none"}
