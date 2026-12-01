"""V94: vehículos y conductores dados de baja (eliminados de Flota, con su historial).

Revision ID: 0076
Revises: 0075
Create Date: 2026-12-01 20:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0076'
down_revision = '0075'
branch_labels = None
depends_on = None


def upgrade():
    for t in ('vehicles', 'drivers'):
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column('baja', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    for t in ('vehicles', 'drivers'):
        with op.batch_alter_table(t) as b:
            b.drop_column('baja')
