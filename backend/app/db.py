"""SQLAlchemy engine/session setup. The API migrates with Alembic (`migrate`); tests build in-memory DBs with `init_db`."""
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app import config


class Base(DeclarativeBase):
    pass


engine = create_engine(config.DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db(bind=engine) -> None:
    """Create all tables (idempotent)."""
    from app import models  # noqa: F401  (register models)

    Base.metadata.create_all(bind)


ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
BASELINE = "0001"  # the Lite (L5) schema


def migrate(bind=engine) -> None:
    """Upgrade the database to the newest Alembic revision. A Lite database built by `create_all` (tables but no
    `alembic_version` row) is first stamped at the Lite baseline, so only the newer revisions run on it (or at head when
    it already has every current table)."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ALEMBIC_INI))
    with bind.begin() as conn:
        cfg.attributes["connection"] = conn
        tables = set(inspect(conn).get_table_names())
        versioned = "alembic_version" in tables and conn.execute(text("SELECT count(*) FROM alembic_version")).scalar()
        if not versioned and "goals" in tables:
            from app import models  # noqa: F401  (register models)
            # create_all already built every current table -> nothing to migrate; else it is a Lite (L5) database.
            command.stamp(cfg, "head" if set(Base.metadata.tables) <= tables else BASELINE)
        command.upgrade(cfg, "head")


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
