"""scripts/check_providers.py: model listing, free-model filter and probe outcomes (mock transport, no network)."""
import importlib.util
from pathlib import Path

import httpx

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_providers.py"


def load():
    spec = importlib.util.spec_from_file_location("check_providers", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ids_and_free_json_models():
    cp = load()
    assert cp.model_ids([{"id": "models/gemini-3.5-flash"}, {"id": "groq-x"}]) == {"gemini-3.5-flash", "groq-x"}
    models = [
        {"id": "a:free", "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": ["response_format"]},
        {"id": "b:free", "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": ["tools"]},
        {"id": "c", "pricing": {"prompt": "0.000001", "completion": "0"}, "supported_parameters": ["response_format"]},
    ]
    assert cp.free_with_json(models) == ["a:free"]


def test_probe_reports_status_and_the_providers_message():
    cp = load()
    slot = {"base_url": "https://p.test/v1", "model": "m"}

    def handler(req):
        assert req.headers["authorization"] == "Bearer k" and b'"max_tokens"' in req.content
        return httpx.Response(404, json=[{"error": {"message": "model retired"}}])  # Gemini answers with a list

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        code, secs, note = cp.probe(c, slot, "k")
    assert (code, note) == ("404", "model retired") and secs >= 0
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={}))) as c:
        assert cp.probe(c, slot, "k")[0] == "200"
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(401, json={"error": "expired"}))) as c:
        assert cp.probe(c, slot, "k")[2] == "expired"
