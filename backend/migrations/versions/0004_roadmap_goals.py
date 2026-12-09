"""M3: free-text roadmap goals (goals.kind/goal_text/parsed/curriculum_status/horizon_weeks), project nodes
(nodes.kind) and validation warnings on a curriculum (curricula.warnings). FULL_SPEC sections 4 and 5.

Existing goals become kind "track" (the Lite MERN flow); existing nodes "topic".

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("goals", schema=None) as batch_op:
        batch_op.add_column(sa.Column("kind", sa.String(length=20), nullable=False, server_default="track"))
        batch_op.add_column(sa.Column("goal_text", sa.String(length=300), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("parsed", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
        batch_op.add_column(sa.Column("curriculum_status", sa.String(length=20), nullable=False,
                                      server_default="ready"))
        batch_op.add_column(sa.Column("horizon_weeks", sa.Integer(), nullable=True))
    with op.batch_alter_table("curricula", schema=None) as batch_op:
        batch_op.add_column(sa.Column("warnings", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    with op.batch_alter_table("nodes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("kind", sa.String(length=20), nullable=False, server_default="topic"))


def downgrade() -> None:
    # one batch per column: several drops in one SQLite batch trip Alembic's dependency sort
    for table, col in [("nodes", "kind"), ("curricula", "warnings"), ("goals", "horizon_weeks"),
                       ("goals", "curriculum_status"), ("goals", "parsed"), ("goals", "goal_text"), ("goals", "kind")]:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_column(col)
