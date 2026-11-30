"""V86: foto del DNI del chofer externo; validación del chofer e ingreso en SAP de las devoluciones.

Revision ID: 0073
Revises: 0072
Create Date: 2026-12-01 01:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0073'
down_revision = '0072'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('drivers') as b:
        b.add_column(sa.Column('foto_dni', sa.String(250), nullable=False, server_default=''))
        b.add_column(sa.Column('empresa', sa.String(160), nullable=False, server_default=''))
    with op.batch_alter_table('return_receipts') as b:
        b.add_column(sa.Column('chofer', sa.JSON(), nullable=False, server_default='{}'))
        b.add_column(sa.Column('sap_ingreso', sa.JSON(), nullable=False, server_default='{}'))


def downgrade():
    with op.batch_alter_table('return_receipts') as b:
        b.drop_column('sap_ingreso')
        b.drop_column('chofer')
    with op.batch_alter_table('drivers') as b:
        b.drop_column('empresa')
        b.drop_column('foto_dni')
