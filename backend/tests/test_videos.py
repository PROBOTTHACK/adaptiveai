"""videos.py: curated by default, live YouTube search behind a key with a weekly cache, and safe fallbacks (no network)."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import videos
from app.engine import graph
from app.models import VideoCache
from tests.conftest import api_goal

NOW = datetime(2026, 10, 20, tzinfo=timezone.utc)


def item(vid, title="T &amp; more", channel="Chan"):
    return {"id": {"kind": "youtube#video", "videoId": vid}, "snippet": {"title": title, "channelTitle": channel}}


def fake(*replies):
    """Client answering each request with the next (status, json) reply; records requests."""
    calls = []
    queue = list(replies)

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        status, body = queue.pop(0)
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def never():
    def handler(req):
        raise AssertionError(f"unexpected request to {req.url.host}")

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_curated_file_covers_every_concept_with_valid_ids():
    data = videos.curated()
    for cid in graph.concepts():
        assert len(data[cid]) >= 3, cid
        assert all(videos.VIDEO_ID.match(v["id"]) and v["title"] and v["channel"] for v in data[cid]), cid


def test_without_a_key_serves_curated_and_never_calls_youtube(db):
    out, source = videos.get_videos(db, "js_fetch", key="", client=never())
    assert source == "curated" and out == videos.curated()["js_fetch"]


def test_with_a_key_searches_by_concept_name_unescapes_and_caches(db):
    client, calls = fake((200, {"items": [item("aaaaaaaaaaa"), item("bad id"), item("bbbbbbbbbbb", "B", "C2")]}))
    out, source = videos.get_videos(db, "js_fetch", key="k", client=client, now=NOW)
    assert source == "youtube"
    assert out == [{"id": "aaaaaaaaaaa", "title": "T & more", "channel": "Chan"}, {"id": "bbbbbbbbbbb", "title": "B", "channel": "C2"}]
    q = calls[0].url.params
    assert q["q"] == "Fetch API tutorial" and q["type"] == "video" and q["key"] == "k" and q["maxResults"] == str(videos.MAX_VIDEOS)
    assert db.get(VideoCache, "js_fetch").videos == out


def test_cache_is_used_within_a_week_and_refreshed_after(db):
    client, calls = fake((200, {"items": [item("aaaaaaaaaaa")]}), (200, {"items": [item("ccccccccccc")]}))
    videos.get_videos(db, "js_fetch", key="k", client=client, now=NOW)
    out, _ = videos.get_videos(db, "js_fetch", key="k", client=client, now=NOW + timedelta(days=6))
    assert len(calls) == 1 and out[0]["id"] == "aaaaaaaaaaa"
    out, _ = videos.get_videos(db, "js_fetch", key="k", client=client, now=NOW + timedelta(days=8))
    assert len(calls) == 2 and out[0]["id"] == "ccccccccccc"


@pytest.mark.parametrize("reply", [(403, {"error": {"message": "quotaExceeded"}}), (500, {}), (200, {"items": []}), (200, {"oops": 1})])
def test_api_failure_falls_back_to_curated(db, reply, caplog):
    client, _ = fake(reply)
    out, source = videos.get_videos(db, "react_hooks", key="secret-key", client=client, now=NOW)
    assert source == "curated" and out == videos.curated()["react_hooks"]
    assert db.get(VideoCache, "react_hooks") is None
    assert "secret-key" not in caplog.text


def test_api_failure_with_a_stale_cache_serves_the_stale_results(db):
    client, _ = fake((200, {"items": [item("aaaaaaaaaaa")]}), (403, {}))
    videos.get_videos(db, "js_fetch", key="k", client=client, now=NOW)
    out, source = videos.get_videos(db, "js_fetch", key="k", client=client, now=NOW + timedelta(days=30))
    assert source == "youtube" and out[0]["id"] == "aaaaaaaaaaa"


def test_network_error_falls_back(db):
    def boom(req):
        raise httpx.ConnectError("down")

    out, source = videos.get_videos(db, "js_fetch", key="k", client=httpx.Client(transport=httpx.MockTransport(boom)), now=NOW)
    assert source == "curated" and out


def test_module_endpoint_returns_curated_videos_without_a_key(api):
    client, _ = api
    h, _, items = api_goal(client, "react", ())
    body = client.get(f"/items/{items[0]['id']}/module", headers=h).json()
    assert body["video_source"] == "curated"
    assert body["videos"] == videos.curated()[items[0]["concept_id"]]
    assert body["video_url"].startswith("https://www.youtube.com/results?search_query=")
