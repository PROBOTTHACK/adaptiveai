"""M6: roadmap topic assessment: node states, attempts, question pools (FULL_SPEC 2.5, section 3).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('node_question_pools',
    sa.Column('scope', sa.String(length=60), nullable=False),
    sa.Column('node_key', sa.String(length=60), nullable=False),
    sa.Column('level', sa.String(length=20), nullable=False),
    sa.Column('questions', sa.JSON(), nullable=False),
    sa.Column('served_by', sa.String(length=40), nullable=False),
    sa.Column('verified_by', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('scope', 'node_key', 'level')
    )
    op.create_table('node_states',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('goal_id', sa.Integer(), nullable=False),
    sa.Column('node_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('weak_subtopics', sa.JSON(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['goal_id'], ['goals.id'], ),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('goal_id', 'node_id')
    )
    with op.batch_alter_table('node_states', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_node_states_goal_id'), ['goal_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_node_states_node_id'), ['node_id'], unique=False)
    op.create_table('node_attempts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('goal_id', sa.Integer(), nullable=False),
    sa.Column('node_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('questions', sa.JSON(), nullable=False),
    sa.Column('responses', sa.JSON(), nullable=True),
    sa.Column('score', sa.Float(), nullable=True),
    sa.Column('per_subtopic', sa.JSON(), nullable=True),
    sa.Column('outcome', sa.String(length=20), nullable=True),
    sa.Column('review', sa.JSON(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['goal_id'], ['goals.id'], ),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('node_attempts', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_node_attempts_goal_id'), ['goal_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_node_attempts_node_id'), ['node_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('node_attempts', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_node_attempts_node_id'))
        batch_op.drop_index(batch_op.f('ix_node_attempts_goal_id'))
    op.drop_table('node_attempts')
    with op.batch_alter_table('node_states', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_node_states_node_id'))
        batch_op.drop_index(batch_op.f('ix_node_states_goal_id'))
    op.drop_table('node_states')
    op.drop_table('node_question_pools')
