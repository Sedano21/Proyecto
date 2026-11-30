"""V83 (30-nov-2026): unidad de la cantidad en el control de costos de importación (TM o kg).

Revision ID: 0066
Revises: 0065
Create Date: 2026-11-30 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0066'
down_revision = '0065'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('import_cost_controls') as b:
        b.add_column(sa.Column('unidad', sa.String(4), nullable=False, server_default='TM'))


def downgrade():
    with op.batch_alter_table('import_cost_controls') as b:
        b.drop_column('unidad')
