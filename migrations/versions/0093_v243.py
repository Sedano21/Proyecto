"""V243: hora en que Comercial creó la OV en SAP (DocTime), autorizada por el usuario el 18-dic-2026.

Columna nueva vacía: no cambia ni borra datos existentes.

Revision ID: 0093
Revises: 0092
Create Date: 2026-12-18 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0093'
down_revision = '0092'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('sales_orders') as b:
        b.add_column(sa.Column('sap_creado_ts', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('sales_orders') as b:
        b.drop_column('sap_creado_ts')
