"""Lesson videos. Default: the hand-picked list in data/videos.json. With YOUTUBE_API_KEY set: the top YouTube search results
for the concept (YouTube Data API v3, search.list), cached per concept for a week. Any API failure serves the last cached
results, else the curated list. Display only; never decides state. Only the concept name is sent, and the key is never logged."""
import html
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import httpx
from sqlalchemy.orm import Session

from app.config import DATA_DIR
from app.engine import graph
from app.models import VideoCache

log = logging.getLogger(__name__)

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
TIMEOUT_S = 8
CACHE_TTL = timedelta(days=7)
MAX_VIDEOS = 6
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


@lru_cache
def curated() -> dict[str, list[dict]]:
    """{concept_id: [{id, title, channel}]} in recommendation order."""
    return json.loads((DATA_DIR / "videos.json").read_text(encoding="utf-8"))


def search_youtube(concept_id: str, key: str, client: httpx.Client) -> list[dict]:
    """Top video results for '<concept> tutorial', by relevance. Raises on HTTP errors or when nothing usable comes back."""
    r = client.get(SEARCH_URL, timeout=TIMEOUT_S, params={
        "part": "snippet", "type": "video", "order": "relevance", "safeSearch": "strict", "relevanceLanguage": "en",
        "maxResults": MAX_VIDEOS, "q": f"{graph.concept_name(concept_id)} tutorial", "key": key})
    r.raise_for_status()
    videos = [{"id": it["id"]["videoId"], "title": html.unescape(it["snippet"]["title"]),
               "channel": html.unescape(it["snippet"]["channelTitle"])}
              for it in r.json().get("items", []) if VIDEO_ID.match(it.get("id", {}).get("videoId", ""))]
    if not videos:
        raise ValueError("no video results")
    return videos


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite drops the timezone


def get_videos(db: Session, concept_id: str, key: str | None = None, client: httpx.Client | None = None,
               now: datetime | None = None) -> tuple[list[dict], str]:
    """(videos, source) with source 'curated' or 'youtube'."""
    key = os.getenv("YOUTUBE_API_KEY", "") if key is None else key
    fallback = curated().get(concept_id, [])
    if not key:
        return fallback, "curated"
    now = now or datetime.now(timezone.utc)
    cached = db.get(VideoCache, concept_id)
    if cached and now - _aware(cached.fetched_at) < CACHE_TTL:
        return cached.videos, "youtube"
    try:
        if client is None:
            with httpx.Client() as own:
                videos = search_youtube(concept_id, key, own)
        else:
            videos = search_youtube(concept_id, key, client)
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
        # Type name only: httpx error messages contain the request URL, which carries the key.
        log.warning("youtube search failed for %s (%s); serving %s", concept_id, type(e).__name__, "cache" if cached else "curated")
        return (cached.videos, "youtube") if cached else (fallback, "curated")
    if cached:
        cached.videos, cached.fetched_at = videos, now
    else:
        db.add(VideoCache(concept_id=concept_id, videos=videos, fetched_at=now))
    db.commit()
    return videos, "youtube"
