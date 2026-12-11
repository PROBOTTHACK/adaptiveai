"""Account endpoints: register, sign in, sign out, who am I. See `auth.py` for how passwords and sessions work."""
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/auth")


class RegisterIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=auth.PASSWORD_LEN[1])
    name: str = Field(min_length=1, max_length=80)


class SignInIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=auth.PASSWORD_LEN[1])


def _signed_in(db: Session, user: User, response: Response, want_token: bool) -> dict:
    token = auth.new_session(db, user)
    db.commit()
    auth.set_cookie(response, token)
    return {**auth.user_out(user), **({"token": token} if want_token else {})}


@router.post("/register", status_code=201)
def register(body: RegisterIn, response: Response, token: bool = False, db: Session = Depends(get_db)) -> dict:
    """Create an account and sign it in. `?token=1` also returns the session token (scripts, tests); browsers use
    the HttpOnly cookie only."""
    try:
        email = auth.check_email(body.email)
        auth.check_password(body.password)
    except ValueError as e:
        raise HTTPException(422, str(e))
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Enter your name.")
    if db.scalar(select(User).where((User.email == email) | (User.name == email))) is not None:
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    user = User(name=email, email=email, display_name=name[:80], password_hash=auth.hash_password(body.password))
    db.add(user)
    db.flush()
    return _signed_in(db, user, response, token)


@router.post("/login")
def login(body: SignInIn, request: Request, response: Response, token: bool = False,
          db: Session = Depends(get_db)) -> dict:
    email, client = auth.normalize_email(body.email), auth.client_address(request)
    if auth.throttled(email, client):
        raise HTTPException(429, "Too many attempts. Wait 15 minutes and try again.")
    user = db.scalar(select(User).where(User.email == email)) if email else None
    if user is None:
        auth.burn_time(body.password)
    if user is None or not auth.verify_password(body.password, user.password_hash):
        auth.record_failure(email, client)
        raise HTTPException(401, auth.BAD_LOGIN)
    auth.clear_failures(email, client)
    return _signed_in(db, user, response, token)


@router.post("/logout")
def logout(response: Response, authorization: str | None = Header(default=None),
           aai_session: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> dict:
    auth.end_session(db, auth.token_from(authorization, aai_session))
    db.commit()
    auth.clear_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(auth.current_user)) -> dict:
    return auth.user_out(user)
