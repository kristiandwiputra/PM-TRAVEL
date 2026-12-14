"""Optional two-way ETA route metadata; legacy trips retain existing behavior.

Revision ID: e14a1202
Revises: d6c9a2b4f701
"""
from alembic import op
import sqlalchemy as sa

revision = 'e14a1202'
down_revision = 'd6c9a2b4f701'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('trips', sa.Column('eta_route_direction', sa.String(12), nullable=True))
    op.create_check_constraint('ck_trips_eta_route_direction', 'trips',
                               "eta_route_direction IS NULL OR eta_route_direction IN ('H_to_TK','TK_to_H')")


def downgrade():
    op.drop_constraint('ck_trips_eta_route_direction', 'trips', type_='check')
    op.drop_column('trips', 'eta_route_direction')
