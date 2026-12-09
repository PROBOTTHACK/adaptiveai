"""M8a: Path Controller: remedial items + links, decisions, node_states.paused_from, node_attempts.remedial_item_id.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('remedial_items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('goal_id', sa.Integer(), nullable=False),
    sa.Column('ref', sa.String(length=130), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('title', sa.String(length=120), nullable=False),
    sa.Column('node_key', sa.String(length=60), nullable=False),
    sa.Column('subtopic_key', sa.String(length=20), nullable=True),
    sa.Column('lesson', sa.JSON(), nullable=False),
    sa.Column('why', sa.String(length=400), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('lesson_done', sa.Boolean(), nullable=False),
    sa.Column('source', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['goal_id'], ['goals.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('remedial_items', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_remedial_items_goal_id'), ['goal_id'], unique=False)
    op.create_table('remedial_links',
    sa.Column('item_id', sa.Integer(), nullable=False),
    sa.Column('node_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['remedial_items.id'], ),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], ),
    sa.PrimaryKeyConstraint('item_id', 'node_id')
    )
    op.create_table('decisions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('goal_id', sa.Integer(), nullable=False),
    sa.Column('agent', sa.String(length=40), nullable=False),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('input_digest', sa.String(length=64), nullable=False),
    sa.Column('output', sa.JSON(), nullable=False),
    sa.Column('source', sa.String(length=60), nullable=False),
    sa.Column('rationale', sa.String(length=1000), nullable=False),
    sa.Column('accepted', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['goal_id'], ['goals.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('decisions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_decisions_goal_id'), ['goal_id'], unique=False)
    with op.batch_alter_table('node_states', schema=None) as batch_op:
        batch_op.add_column(sa.Column('paused_from', sa.String(length=20), nullable=True))
    with op.batch_alter_table('node_attempts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('remedial_item_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key('fk_node_attempts_remedial_item', 'remedial_items', ['remedial_item_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('node_attempts', schema=None) as batch_op:
        batch_op.drop_constraint('fk_node_attempts_remedial_item', type_='foreignkey')
        batch_op.drop_column('remedial_item_id')
    with op.batch_alter_table('node_states', schema=None) as batch_op:
        batch_op.drop_column('paused_from')
    with op.batch_alter_table('decisions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_decisions_goal_id'))
    op.drop_table('decisions')
    op.drop_table('remedial_links')
    with op.batch_alter_table('remedial_items', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_remedial_items_goal_id'))
    op.drop_table('remedial_items')
