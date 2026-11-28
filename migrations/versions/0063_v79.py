"""V79 (28-nov-2026): Seguridad contrasta el checklist vehicular y valida unidades, traslados y llegadas.

Revision ID: 0063
Revises: 0062
Create Date: 2026-11-28 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0063'
down_revision = '0062'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('vehicle_checklists') as b:
        b.add_column(sa.Column('items_seguridad', sa.JSON(), nullable=False, server_default='{}'))
    with op.batch_alter_table('arrival_checks') as b:
        b.add_column(sa.Column('estado_ok', sa.Boolean(), nullable=True))
        b.add_column(sa.Column('vehiculo_ok', sa.Boolean(), nullable=True))
        b.add_column(sa.Column('detalle', sa.JSON(), nullable=False, server_default='{}'))


def downgrade():
    with op.batch_alter_table('arrival_checks') as b:
        b.drop_column('detalle')
        b.drop_column('vehiculo_ok')
        b.drop_column('estado_ok')
    with op.batch_alter_table('vehicle_checklists') as b:
        b.drop_column('items_seguridad')
