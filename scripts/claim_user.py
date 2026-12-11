"""Give an old name-only account (from before email + password sign-in) an email and password, keeping its goals.

Usage: .venv\\Scripts\\python scripts\\claim_user.py --name ada --email ada@example.com
The password is asked for twice (never passed on the command line, so it stays out of shell history).
"""
import argparse
import getpass
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)  # DATABASE_URL is relative to backend/, like `make api`
from sqlalchemy import select  # noqa: E402

from app import auth  # noqa: E402
from app.db import SessionLocal, migrate  # noqa: E402
from app.models import User  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="the old account's name")
    ap.add_argument("--email", required=True)
    a = ap.parse_args()
    try:
        email = auth.check_email(a.email)
    except ValueError as e:
        print(e)
        return 1
    migrate()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.name == a.name))
        if user is None or user.email:
            print(f"no name-only account called {a.name!r}" if user is None else f"{a.name!r} already has an email")
            return 1
        if db.scalar(select(User).where((User.email == email) | (User.name == email))):
            print(f"{email} is already used by another account")
            return 1
        password = getpass.getpass("New password: ")
        if password != getpass.getpass("Again: "):
            print("the passwords differ")
            return 1
        try:
            auth.check_password(password)
        except ValueError as e:
            print(e)
            return 1
        user.email, user.display_name = email, user.display_name or user.name
        user.password_hash = auth.hash_password(password)
        db.commit()
    print(f"{a.name} can now sign in as {email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
