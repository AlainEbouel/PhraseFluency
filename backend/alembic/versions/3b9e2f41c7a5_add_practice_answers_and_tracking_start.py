"""add practice_answers and practice_tracking_started_at

Revision ID: 3b9e2f41c7a5
Revises: 7d68876cc6f4
Create Date: 2026-11-26 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '3b9e2f41c7a5'
down_revision: Union[str, None] = '7d68876cc6f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'practice_answers',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('series_goal', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_practice_answers_user_created', 'practice_answers', ['user_id', 'created_at']
    )
    # Existing users start their calendar at the deployment of this migration: no history is reconstructed.
    op.add_column(
        'user_learning_state',
        sa.Column(
            'practice_tracking_started_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text('now()'),
        ),
    )


def downgrade() -> None:
    op.drop_column('user_learning_state', 'practice_tracking_started_at')
    op.drop_index('ix_practice_answers_user_created', table_name='practice_answers')
    op.drop_table('practice_answers')
