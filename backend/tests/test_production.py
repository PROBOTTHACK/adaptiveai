"""Production readiness: security headers, the /api prefix, serving the built frontend, health, setup warnings,
and (with TEST_DATABASE_URL) the migrations on Postgres."""
import os

import pytest
from fastapi.testclient import TestClient

from app import config, main
from conftest import sign_in


def test_every_response_has_security_headers_and_api_responses_are_not_cached(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    r = client.get("/api/clusters")
    for k in ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy", "Content-Security-Policy"):
        assert r.headers[k] == main.SECURITY_HEADERS[k]
    assert r.headers["Strict-Transport-Security"].startswith("max-age=") and r.headers["Cache-Control"] == "no-store"


def test_api_prefix_reaches_the_same_routes(api):
    client, _ = api
    h = sign_in(client)
    assert client.get("/api/goals", headers=h).json() == client.get("/goals", headers=h).json() == []
    assert client.get("/api/auth/me", headers=h).json()["email"] == "ada@example.com"
    assert client.get("/api/goals").status_code == 401


def test_the_built_frontend_is_served_with_a_client_route_fallback(api, monkeypatch, tmp_path):
    client, _ = api
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("no", encoding="utf-8")
    monkeypatch.setattr(config, "SERVE_FRONTEND", str(tmp_path))
    assert client.get("/").text == "<html>app</html>" and client.get("/").headers["Cache-Control"] == "no-cache"
    js = client.get("/assets/app.js")
    assert js.text == "console.log(1)" and "immutable" in js.headers["Cache-Control"]
    assert client.get("/verify/abc123").text == "<html>app</html>"  # the page, not the JSON
    assert client.get("/api/verify/abc123").json() == {"valid": False}
    assert client.get("/../secret.txt").text == "<html>app</html>"  # never outside the folder
    assert client.post("/auth/login", json={"email": "x@example.com", "password": "12345678"}).status_code == 401
    assert client.get("/health").json() == {"status": "ok"}


def test_health_reports_an_unreachable_database(monkeypatch):
    class Broken:
        def connect(self):
            raise RuntimeError("down")
    monkeypatch.setattr(main, "engine", Broken())
    r = TestClient(main.app).get("/health")
    assert r.status_code == 503 and r.json()["database"] == "unreachable"


def test_unhandled_errors_never_show_internals(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(main.fastapi_app.router, "routes", list(main.fastapi_app.router.routes))

    @main.fastapi_app.get("/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    r = TestClient(main.app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500 and r.json() == {"detail": main.SERVER_ERROR} and "secret" not in r.text


def test_startup_problems_name_the_risky_settings(monkeypatch):
    monkeypatch.setattr(config, "LLM_MODE", "live")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)
    monkeypatch.setattr(config, "PUBLIC_BASE_URL", "")
    monkeypatch.setattr(config, "ADMIN_EMAILS", set())
    text = " ".join(main.startup_problems())
    for word in ("no provider key", "COOKIE_SECURE", "PUBLIC_BASE_URL", "ADMIN_EMAILS"):
        assert word in text
    monkeypatch.setattr(config, "LLM_MODE", "mock")
    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    monkeypatch.setattr(config, "PUBLIC_BASE_URL", "https://learn.example.com")
    monkeypatch.setattr(config, "ADMIN_EMAILS", {"a@example.com"})
    assert main.startup_problems() == []


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="set TEST_DATABASE_URL to a throwaway Postgres")
def test_postgres_migrates_to_the_models_and_back():
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from sqlalchemy import text

    from app.db import ALEMBIC_INI, Base, make_engine, migrate

    engine = make_engine(os.environ["TEST_DATABASE_URL"])
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    migrate(engine)
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
    cfg = Config(str(ALEMBIC_INI))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
    engine.dispose()
