"""M8b: learner_signals (Learner Monitor snapshots, coach notes and events, FULL_SPEC 2.6).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('learner_signals',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('goal_id', sa.Integer(), nullable=False),
    sa.Column('node_id', sa.Integer(), nullable=True),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('value', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['goal_id'], ['goals.id'], ),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('learner_signals', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_learner_signals_goal_id'), ['goal_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('learner_signals', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_learner_signals_goal_id'))
    op.drop_table('learner_signals')
