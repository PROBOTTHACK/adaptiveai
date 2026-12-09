"""M5: web grounding: search cache + curriculum sources (FULL_SPEC section 8).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('web_cache',
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('provider', sa.String(length=20), nullable=False),
    sa.Column('query', sa.String(length=200), nullable=False),
    sa.Column('hits', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('key')
    )
    with op.batch_alter_table('curricula', schema=None) as batch_op:
        batch_op.add_column(sa.Column('sources', sa.JSON(), server_default=sa.text("'[]'"), nullable=False))
        batch_op.add_column(sa.Column('evidence_kind', sa.String(length=10), server_default='none', nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('curricula', schema=None) as batch_op:
        batch_op.drop_column('evidence_kind')
    with op.batch_alter_table('curricula', schema=None) as batch_op:
        batch_op.drop_column('sources')
    op.drop_table('web_cache')
