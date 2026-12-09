"""M7: roadmap lessons: syllabi, composed lessons, lesson progress (FULL_SPEC 2.3, 2.4).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('node_syllabi',
    sa.Column('scope', sa.String(length=60), nullable=False),
    sa.Column('node_key', sa.String(length=60), nullable=False),
    sa.Column('level', sa.String(length=20), nullable=False),
    sa.Column('lessons', sa.JSON(), nullable=False),
    sa.Column('served_by', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('scope', 'node_key', 'level')
    )
    op.create_table('lesson_contents',
    sa.Column('scope', sa.String(length=60), nullable=False),
    sa.Column('node_key', sa.String(length=60), nullable=False),
    sa.Column('lesson_key', sa.String(length=60), nullable=False),
    sa.Column('level', sa.String(length=20), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('content', sa.JSON(), nullable=False),
    sa.Column('sources', sa.JSON(), nullable=False),
    sa.Column('grounded', sa.Boolean(), nullable=False),
    sa.Column('served_by', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('scope', 'node_key', 'lesson_key', 'level', 'version')
    )
    op.create_table('lesson_progress',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('goal_id', sa.Integer(), nullable=False),
    sa.Column('node_id', sa.Integer(), nullable=False),
    sa.Column('lesson_key', sa.String(length=60), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('minutes_spent', sa.Integer(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['goal_id'], ['goals.id'], ),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('goal_id', 'node_id', 'lesson_key')
    )
    with op.batch_alter_table('lesson_progress', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_lesson_progress_goal_id'), ['goal_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_lesson_progress_node_id'), ['node_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('lesson_progress', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_lesson_progress_node_id'))
        batch_op.drop_index(batch_op.f('ix_lesson_progress_goal_id'))
    op.drop_table('lesson_progress')
    op.drop_table('lesson_contents')
    op.drop_table('node_syllabi')
