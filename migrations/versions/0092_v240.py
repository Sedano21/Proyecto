"""V240: variantes de fechas de un mismo lote en SAP (mismo número de lote con otra FP y FV).

Columna nueva con lista vacía: no cambia ni borra datos existentes.

Revision ID: 0092
Revises: 0091
Create Date: 2026-12-18 16:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0092'
down_revision = '0091'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('stock_lots') as b:
        b.add_column(sa.Column('variantes', sa.JSON(), nullable=False, server_default='[]'))


def downgrade():
    with op.batch_alter_table('stock_lots') as b:
        b.drop_column('variantes')
