"""SPEC section 9 acceptance criteria A-E, one test each, through the real HTTP API (isolated in-memory DB, mock LLM)."""
import httpx
import pytest

from app import config, llm
from tests.conftest import JS_AND_HTML, api_goal, pass_item

REACT_PATH = ["react_basics", "react_hooks", "react_data_fetching"]
KEY_ENVS = ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "MISTRAL_API_KEY")


def path(client, h, gid) -> dict:
    return client.get(f"/goals/{gid}/path", headers=h).json()


def to_branch(client, h, items) -> dict:
    """Pass the first two React modules, then fail Data Fetching on the Fetch API questions only."""
    for it in items[:2]:
        assert pass_item(client, h, it["id"])["outcome"] == "advance"
    return pass_item(client, h, items[2]["id"], wrong={"js_fetch"})


def test_A_diagnostic_skips_concepts_answered_correctly(api):
    client, _ = api
    h, gid, items = api_goal(client, "react", JS_AND_HTML)
    assert [i["concept_id"] for i in items] == REACT_PATH  # every correctly answered concept is skipped
    assert [i["status"] for i in items] == ["available", "locked", "locked"]
    mastery = path(client, h, gid)["mastery"]
    assert all(mastery[c] == {"confidence": 1.0, "mastered": True} for c in JS_AND_HTML)
    assert all(mastery[c]["confidence"] == 0.0 and not mastery[c]["mastered"] for c in REACT_PATH)


def test_B_failing_on_fetch_questions_branches_to_js_fetch_and_pauses_parent(api):
    client, _ = api
    h, gid, items = api_goal(client, "react", JS_AND_HTML)  # js_fetch skipped by the diagnostic
    body = to_branch(client, h, items)
    assert body["outcome"] == "branch_created" and body["passed"] is False
    p = path(client, h, gid)
    parent = p["items"][2]
    assert parent["id"] == items[2]["id"] and parent["status"] == "paused"
    [branch] = parent["branches"]
    assert branch["id"] == body["branch_id"] and branch["status"] == "active" and branch["depth"] == 1
    assert [(i["concept_id"], i["kind"], i["status"]) for i in branch["items"]] == [("js_fetch", "branch", "available")]
    assert p["active_branches"] == [{"branch_id": branch["id"], "parent_item_id": parent["id"],
                                     "parent_title": parent["title"], "gap_concepts": ["Fetch API"]}]
    assert p["mastery"]["js_fetch"]["mastered"] is False


def test_C_passing_the_branch_returns_to_the_same_parent_item(api):
    client, _ = api
    h, gid, items = api_goal(client, "react", JS_AND_HTML)
    to_branch(client, h, items)
    branch_item = path(client, h, gid)["items"][2]["branches"][0]["items"][0]
    assert pass_item(client, h, branch_item["id"])["outcome"] == "merged"
    parent = path(client, h, gid)["items"][2]
    assert parent["id"] == items[2]["id"] and parent["status"] == "in_progress"  # SAME item, back in progress
    assert parent["branches"][0]["status"] == "resolved"
    assert path(client, h, gid)["active_branches"] == []


def test_D_mastering_react_issues_a_certificate_that_verifies(api):
    client, _ = api
    h, gid, items = api_goal(client, "react", JS_AND_HTML)
    to_branch(client, h, items)
    pass_item(client, h, path(client, h, gid)["items"][2]["branches"][0]["items"][0]["id"])
    body = pass_item(client, h, items[2]["id"])
    assert body["outcome"] == "goal_completed"
    [cert] = body["new_certificates"]
    assert cert["cluster_id"] == "react"
    v = client.get(f"/verify/{cert['public_id']}").json()  # public: no X-User-Id header
    assert v["valid"] is True and v["holder"] == "ada" and v["cluster_id"] == "react"
    pdf = client.get(f"/certificates/{cert['public_id']}/pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    assert client.get("/verify/not-a-real-id").json() == {"valid": False}
    assert [c["public_id"] for c in path(client, h, gid)["certificates"]] == [cert["public_id"]]


@pytest.mark.parametrize("mode, served", [("mock", "mock"), ("live", "template")])
def test_E_works_with_no_api_keys(api, monkeypatch, mode, served):
    """No keys: every lesson opens (template), and no HTTP client is ever created, in mock AND in live mode."""
    for k in KEY_ENVS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(config, "LLM_MODE", mode)

    def no_network(*a, **k):
        raise AssertionError("network client created without API keys")

    monkeypatch.setattr(llm.httpx, "Client", no_network)
    client, _ = api
    h, gid, items = api_goal(client, "react", JS_AND_HTML)
    for it in items:
        r = client.get(f"/items/{it['id']}/module", headers=h)
        assert r.status_code == 200
        body = r.json()
        assert body["served_by"] == served and llm.Lesson.model_validate(body["lesson"])
        assert body["video_url"].startswith("https://www.youtube.com/results?search_query=")


def test_live_generation_crash_still_serves_a_template_lesson(api, monkeypatch):
    """SPEC section 6: an LLM failure never reaches the client as a raw error."""
    monkeypatch.setattr(config, "LLM_MODE", "live")

    def crash(cid):
        raise httpx.ConnectError("provider down")

    monkeypatch.setattr(llm, "generate_lesson", crash)
    client, _ = api
    h, _, items = api_goal(client, "react", JS_AND_HTML)
    r = client.get(f"/items/{items[0]['id']}/module", headers=h)
    assert r.status_code == 200 and r.json()["served_by"] == "template"
