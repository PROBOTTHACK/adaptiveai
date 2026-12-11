"""Email + password accounts and sessions (auth.py, auth_routes.py)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import auth, config
from app.models import AuthSession, User
from conftest import PASSWORD, sign_in

ADA = {"email": "Ada@Example.com ", "password": PASSWORD, "name": "Ada Lovelace"}


def test_register_signs_in_with_a_secure_cookie_and_me_works(api, monkeypatch):
    client, make = api
    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    r = client.post("/auth/register", json=ADA)
    assert r.status_code == 201 and "token" not in r.json()  # browsers never see the token
    assert r.json() == {"user_id": r.json()["user_id"], "name": "Ada Lovelace", "email": "ada@example.com",
                        "is_admin": False}
    cookie = r.headers["set-cookie"].lower()
    assert "aai_session=" in cookie and "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    token = r.cookies["aai_session"]
    assert client.get("/auth/me", cookies={"aai_session": token}).json()["email"] == "ada@example.com"
    with make() as s:
        u = s.scalar(select(User))
        assert u.password_hash.startswith("scrypt$") and PASSWORD not in u.password_hash
        assert s.scalar(select(AuthSession)).token_hash != token  # only the hash is stored
    assert client.post("/auth/register", json={**ADA, "email": "ada@example.com"}).status_code == 409


def test_bad_input_is_rejected(api):
    client, _ = api
    assert client.post("/auth/register", json={**ADA, "email": "not-an-email"}).status_code == 422
    assert client.post("/auth/register", json={**ADA, "password": "short"}).status_code == 422
    assert client.post("/auth/register", json={**ADA, "name": "  "}).status_code == 422


def test_login_logout_and_the_same_answer_for_unknown_email_and_wrong_password(api):
    client, _ = api
    client.post("/auth/register", json=ADA)
    client.cookies.clear()
    wrong = client.post("/auth/login", json={"email": "ada@example.com", "password": "nope-nope-nope"})
    unknown = client.post("/auth/login", json={"email": "who@example.com", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()
    ok = client.post("/auth/login?token=1", json={"email": " ADA@example.com", "password": PASSWORD})
    assert ok.status_code == 200
    h = {"Authorization": f"Bearer {ok.json()['token']}"}
    client.cookies.clear()
    assert client.get("/goals", headers=h).status_code == 200
    assert client.post("/auth/logout", headers=h).json() == {"ok": True}
    assert client.get("/goals", headers=h).status_code == 401  # the session is gone


def test_routes_need_a_session_and_the_old_header_does_nothing(api):
    client, _ = api
    h = sign_in(client)
    assert client.get("/goals").status_code == 401
    assert client.get("/goals", headers={"X-User-Id": h["X-Test-User-Id"]}).status_code == 401
    assert client.post("/login", json={"name": "ada"}).status_code in (404, 405)  # name-only sign-in is gone


def test_expired_sessions_are_refused(api):
    client, make = api
    h = sign_in(client)
    with make() as s:
        s.scalar(select(AuthSession)).expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        s.commit()
    assert client.get("/auth/me", headers=h).status_code == 401


def test_repeated_failures_are_throttled(api):
    client, _ = api
    client.post("/auth/register", json=ADA)
    bad = {"email": "ada@example.com", "password": "wrong-password"}
    codes = [client.post("/auth/login", json=bad).status_code for _ in range(auth.THROTTLE_MAX + 1)]
    assert codes[:-1] == [401] * auth.THROTTLE_MAX and codes[-1] == 429
    assert client.post("/auth/login", json={**bad, "password": PASSWORD}).status_code == 429  # even the right one


def test_admins_come_from_admin_emails(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(config, "ADMIN_EMAILS", {"ada@example.com"})
    assert client.get("/auth/me", headers=sign_in(client, "ada")).json()["is_admin"] is True
    assert client.get("/auth/me", headers=sign_in(client, "bob")).json()["is_admin"] is False


def test_password_hashes_verify_and_carry_their_parameters():
    stored = auth.hash_password("s3cret-pass")
    assert auth.verify_password("s3cret-pass", stored) and not auth.verify_password("other-pass", stored)
    assert not auth.verify_password("s3cret-pass", None) and not auth.verify_password("x", "garbage")
    assert stored != auth.hash_password("s3cret-pass")  # salted
