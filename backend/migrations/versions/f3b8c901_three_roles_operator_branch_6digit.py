"""Add operator status/branch fields and trip counter scheduling for 3-role workflow.

Revision ID: f3b8c901
Revises: e14a1202
"""
from alembic import op
import sqlalchemy as sa

revision = 'f3b8c901'
down_revision = 'e14a1202'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('TRUE')))
    op.add_column('users', sa.Column('agency_branch', sa.String(40), nullable=True))
    op.add_column('users', sa.Column('suspended_reason', sa.String(255), nullable=True))
    op.add_column('users', sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True))

    op.add_column('trips', sa.Column('scheduled_departure_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('trips', sa.Column('agency_branch', sa.String(40), nullable=True))
    op.add_column('trips', sa.Column('passenger_count', sa.Integer(), nullable=False, server_default=sa.text('0')))


def downgrade():
    op.drop_column('trips', 'passenger_count')
    op.drop_column('trips', 'agency_branch')
    op.drop_column('trips', 'scheduled_departure_at')

    op.drop_column('users', 'updated_at')
    op.drop_column('users', 'suspended_reason')
    op.drop_column('users', 'agency_branch')
    op.drop_column('users', 'is_active')
