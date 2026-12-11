"""M1: Alembic migrations match the models; Lite databases (create_all, no alembic_version) are upgraded in place."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app import models  # noqa: F401
from app.db import ALEMBIC_INI, REVISION_TABLES, Base, migrate, revision_for_tables
from app.engine.graph_store import view_for_goal
from app.models import Goal

GRAPH_TABLES = {"curricula", "nodes", "node_edges", "subtopics"}


def _engine(tmp_path, name="t.db"):
    return create_engine(f"sqlite:///{tmp_path / name}")


def _version(engine) -> str | None:
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def _unversioned_at(engine, revision: str) -> None:
    """The schema of `revision` without an alembic_version row (= a database built by that milestone's create_all)."""
    migrate(engine)
    cfg = Config(str(ALEMBIC_INI))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, revision)
        conn.execute(text("DELETE FROM alembic_version"))


def test_upgrade_from_empty_matches_the_models(tmp_path):
    engine = _engine(tmp_path)
    migrate(engine)
    assert _version(engine) == "0013"
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"render_as_batch": True}), Base.metadata)
    assert diff == []


def test_lite_database_is_stamped_and_upgraded_keeping_data(tmp_path):
    engine = _engine(tmp_path)
    _unversioned_at(engine, "0001")  # what L5's create_all built
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, name) VALUES (1, 'old')"))
        conn.execute(text("INSERT INTO goals (id, user_id, cluster_id, deadline, weekly_hours, status, diagnostic, "
                          "diagnostic_done, profile, plan_source, plan_rationale) VALUES "
                          "(1, 1, 'react', :d, 5, 'active', '[]', 0, '{}', 'standard', '')"), {"d": "2027-01-01"})
    migrate(engine)
    assert _version(engine) == "0013"
    assert GRAPH_TABLES <= set(inspect(engine).get_table_names())
    with Session(engine) as db:
        assert db.get(Goal, 1).cluster_id == "react"
        assert "react_basics" in view_for_goal(db, 1).target_concepts()  # backfilled from the template


def test_unversioned_database_with_every_table_is_stamped_head(tmp_path):
    engine = _engine(tmp_path)
    Base.metadata.create_all(engine)  # e.g. built by init_db after M1
    migrate(engine)
    assert _version(engine) == "0013"


def test_migrate_is_idempotent_and_downgrade_works(tmp_path):
    engine = _engine(tmp_path)
    migrate(engine)
    migrate(engine)
    cfg = Config(str(ALEMBIC_INI))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0001")
    assert not GRAPH_TABLES & set(inspect(engine).get_table_names())
    assert _version(engine) == "0001"
    migrate(engine)
    assert GRAPH_TABLES <= set(inspect(engine).get_table_names())


def test_unversioned_m1_database_is_stamped_0002_and_gets_agent_runs(tmp_path):
    engine = _engine(tmp_path)
    _unversioned_at(engine, "0002")  # what an M1 checkout's create_all built
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, name) VALUES (1, 'm1')"))
    migrate(engine)  # used to stamp 0001 and fail on "table curricula already exists"
    assert _version(engine) == "0013"
    assert "agent_runs" in inspect(engine).get_table_names()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT name FROM users WHERE id = 1")).scalar() == "m1"


def test_revision_tables_cover_the_models_and_pick_the_newest_complete_revision():
    created = [t for _, tables in REVISION_TABLES for t in tables]
    assert len(created) == len(set(created))
    assert {t for t in created if "." not in t} == set(Base.metadata.tables)
    for col in (c for c in created if "." in c):
        table, name = col.split(".")
        assert name in Base.metadata.tables[table].c, col
    lite, graph, runs, roadmap, job_table, web, nodes, lessons, paths, signals, cert_title, requests, accounts = (
        tables for _, tables in REVISION_TABLES)
    assert revision_for_tables(lite) == "0001"
    assert revision_for_tables(lite | graph) == "0002"
    assert revision_for_tables(lite | graph | runs) == "0003"
    assert revision_for_tables(lite | graph | runs | roadmap) == "0004"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table) == "0005"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table | web) == "0006"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table | web | nodes) == "0007"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table | web | nodes | lessons) == "0008"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table | web | nodes | lessons | paths) == "0009"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table | web | nodes | lessons | paths
                               | signals) == "0010"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table | web | nodes | lessons | paths
                               | signals | cert_title) == "0011"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table | web | nodes | lessons | paths
                               | signals | cert_title | requests) == "0012"
    assert revision_for_tables(lite | graph | runs | roadmap | job_table | web | nodes | lessons | paths
                               | signals | cert_title | requests | accounts) == "0013"
    assert revision_for_tables(lite | runs) == "0001"  # a gap stops at the last complete revision


def test_unversioned_m2_database_gets_the_roadmap_columns(tmp_path):
    engine = _engine(tmp_path)
    _unversioned_at(engine, "0003")  # what an M2 create_all database looks like
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, name) VALUES (1, 'm2')"))
        conn.execute(text("INSERT INTO goals (id, user_id, cluster_id, deadline, weekly_hours, status, diagnostic, "
                          "diagnostic_done, profile, plan_source, plan_rationale) VALUES "
                          "(1, 1, 'react', '2027-01-01', 5, 'active', '[]', 0, '{}', 'standard', '')"))
    migrate(engine)
    assert _version(engine) == "0013"
    with Session(engine) as db:
        goal = db.get(Goal, 1)
        assert (goal.kind, goal.goal_text, goal.parsed, goal.curriculum_status) == ("track", "", {}, "ready")
