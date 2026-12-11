"""Accounts: email + password, server-side sessions (standard library only).

- Passwords: `hashlib.scrypt` (n=2**14, r=8, p=1, 16-byte random salt), stored as `scrypt$n$r$p$salt$hash` (hex),
  compared in constant time. Never logged, never returned.
- Sessions: a random `secrets.token_urlsafe(32)` token; only its sha256 is stored (`sessions` table), valid
  `SESSION_DAYS`. Browsers get it in an HttpOnly cookie; scripts and tests may send `Authorization: Bearer <token>`.
- Sign-in throttle: 10 failed attempts per email + client address in 15 minutes -> 429 (in memory: one worker).
"""
import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import Cookie, Depends, Header, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import config
from app.db import get_db
from app.models import AuthSession, User

COOKIE = "aai_session"
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?(?:\.[A-Za-z0-9-]{1,63})+$")
PASSWORD_LEN = (8, 128)
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}
THROTTLE_MAX, THROTTLE_WINDOW_S = 10, 15 * 60
BAD_LOGIN = "Wrong email or password."
SIGN_IN_AGAIN = "Please sign in again."

_fails: dict[str, deque] = defaultdict(deque)
_fails_lock = threading.Lock()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --- passwords ---

def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def check_email(email: str) -> str:
    """The normalized email, or ValueError for the learner."""
    e = normalize_email(email)
    if len(e) > 254 or not EMAIL_RE.match(e):
        raise ValueError("Enter a valid email address.")
    return e


def check_password(password: str) -> None:
    if not isinstance(password, str) or not PASSWORD_LEN[0] <= len(password) <= PASSWORD_LEN[1]:
        raise ValueError(f"Use a password of {PASSWORD_LEN[0]} to {PASSWORD_LEN[1]} characters.")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=64 * 1024 * 1024, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    try:
        kind, n, r, p, salt, digest = (stored or "").split("$")
        if kind != "scrypt":
            return False
        return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p)),
                                   bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


_DUMMY_HASH = None


def burn_time(password: str) -> None:
    """Same work as a real check, so an unknown email takes as long as a wrong password."""
    global _DUMMY_HASH
    _DUMMY_HASH = _DUMMY_HASH or hash_password("dummy-password")
    verify_password(password, _DUMMY_HASH)


# --- throttle ---

def _throttle_key(email: str, client: str) -> str:
    return f"{normalize_email(email)}|{client}"


def throttled(email: str, client: str) -> bool:
    cutoff = time.monotonic() - THROTTLE_WINDOW_S
    with _fails_lock:
        q = _fails[_throttle_key(email, client)]
        while q and q[0] < cutoff:
            q.popleft()
        return len(q) >= THROTTLE_MAX


def record_failure(email: str, client: str) -> None:
    with _fails_lock:
        _fails[_throttle_key(email, client)].append(time.monotonic())


def clear_failures(email: str, client: str) -> None:
    with _fails_lock:
        _fails.pop(_throttle_key(email, client), None)


def reset_throttle() -> None:
    with _fails_lock:
        _fails.clear()


# --- sessions ---

def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_session(db: Session, user: User) -> str:
    """Create a session row (the caller commits) and return the raw token, which is never stored."""
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(user_id=user.id, token_hash=_digest(token), expires_at=_now() + timedelta(days=config.SESSION_DAYS)))
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at < _now()))
    return token


def end_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _digest(token)))


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, max_age=config.SESSION_DAYS * 86400, httponly=True,
                        secure=config.COOKIE_SECURE, samesite="lax", path="/")


def clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/", httponly=True, secure=config.COOKIE_SECURE, samesite="lax")


def token_from(authorization: str | None, cookie: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip() or None
    return cookie or None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)  # SQLite returns naive datetimes


def user_for_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    row = db.scalar(select(AuthSession).where(AuthSession.token_hash == _digest(token)))
    if row is None or _aware(row.expires_at) <= _now():
        return None
    seen = row.last_seen_at and _aware(row.last_seen_at)
    if seen is None or _now() - seen > timedelta(hours=1):  # at most one write per hour per session
        row.last_seen_at = _now()
        db.commit()
    return db.get(User, row.user_id)


def current_user(authorization: str | None = Header(default=None), aai_session: str | None = Cookie(default=None),
                 db: Session = Depends(get_db)) -> User:
    """FastAPI dependency: the signed-in user, or 401."""
    user = user_for_token(db, token_from(authorization, aai_session))
    if user is None:
        raise HTTPException(401, SIGN_IN_AGAIN)
    return user


def is_admin(user: User) -> bool:
    return bool(user.email) and user.email.lower() in config.ADMIN_EMAILS


def client_address(request: Request) -> str:
    return request.client.host if request.client else "?"


def user_out(user: User) -> dict:
    return {"user_id": user.id, "name": user.shown_name, "email": user.email, "is_admin": is_admin(user)}
