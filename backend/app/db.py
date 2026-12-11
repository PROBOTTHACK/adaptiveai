"""SQLAlchemy engine/session setup. The API migrates with Alembic (`migrate`); tests build in-memory DBs with `init_db`."""
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app import config


class Base(DeclarativeBase):
    pass


BUSY_TIMEOUT_S = 30


def sqlite_pragmas(dbapi_conn, _record) -> None:
    """WAL (readers never wait for a writer) + wait up to 30s for another writer instead of failing after 5s:
    a background job and a request often write at the same time (FastAPI runs routes in threads)."""
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_S * 1000}")
    cur.close()


def make_engine(url: str, **kw):
    """An engine; SQLite file databases get the pragmas above. Others (Postgres: `postgresql+psycopg://...`) check
    pooled connections before use, so a restarted database server doesn't fail the next request."""
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, **kw)
    eng = create_engine(url, connect_args={"check_same_thread": False, "timeout": BUSY_TIMEOUT_S}, **kw)
    if ":memory:" not in url and url.rstrip("/") not in ("sqlite:", "sqlite:/"):
        event.listen(eng, "connect", sqlite_pragmas)
    return eng


engine = make_engine(config.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db(bind=engine) -> None:
    """Create all tables (idempotent)."""
    from app import models  # noqa: F401  (register models)

    Base.metadata.create_all(bind)


ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
BASELINE = "0001"  # the Lite (L5) schema
# What each revision adds, oldest first: "table" for a new table, "table.column" for a column added to an older table.
# Register every new revision here (a test checks the tables and columns against the models).
REVISION_TABLES: list[tuple[str, set[str]]] = [
    ("0001", {"users", "goals", "mastery", "branches", "path_items", "module_content", "question_pools",
              "test_attempts", "certificates"}),
    ("0002", {"curricula", "nodes", "node_edges", "subtopics"}),
    ("0003", {"agent_runs"}),
    ("0004", {"goals.kind", "goals.goal_text", "goals.parsed", "goals.curriculum_status", "goals.horizon_weeks",
              "curricula.warnings", "nodes.kind"}),
    ("0005", {"jobs"}),
    ("0006", {"web_cache", "curricula.sources", "curricula.evidence_kind"}),
    ("0007", {"node_states", "node_attempts", "node_question_pools"}),
    ("0008", {"node_syllabi", "lesson_contents", "lesson_progress"}),
    ("0009", {"remedial_items", "remedial_links", "decisions"}),
    ("0010", {"learner_signals"}),
    ("0011", {"certificates.title"}),
    ("0012", {"llm_requests"}),
    ("0013", {"users.email", "users.password_hash", "users.display_name", "users.created_at", "sessions"}),
]


def revision_for_tables(tables: set[str]) -> str:
    """Newest revision whose tables/columns, and every older revision's, all exist (at least the Lite baseline).
    `tables` holds table names and "table.column" names."""
    found = BASELINE
    for rev, created in REVISION_TABLES:
        if not created <= tables:
            break
        found = rev
    return found


def migrate(bind=engine) -> None:
    """Upgrade the database to the newest Alembic revision. A database built by `create_all` (tables but no
    `alembic_version` row, e.g. Lite L5 or an M1 checkout) is first stamped at the newest revision whose tables it
    already has, so only the newer revisions run on it."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ALEMBIC_INI))
    with bind.begin() as conn:
        cfg.attributes["connection"] = conn
        insp = inspect(conn)
        tables = set(insp.get_table_names())
        versioned = "alembic_version" in tables and conn.execute(text("SELECT count(*) FROM alembic_version")).scalar()
        if not versioned and "goals" in tables:
            columns = {f"{t}.{c['name']}" for t in tables for c in insp.get_columns(t)}
            command.stamp(cfg, revision_for_tables(tables | columns))
        command.upgrade(cfg, "head")


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
