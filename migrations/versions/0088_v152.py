"""V152: acción correctiva o motivo de Producción cuando la merma sale fuera de rango.

Columna nueva con valor vacío: no cambia ni borra datos existentes.

Revision ID: 0088
Revises: 0087
Create Date: 2026-12-10 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0088'
down_revision = '0087'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('merma_validations') as b:
        b.add_column(sa.Column('accion_produccion', sa.JSON(), nullable=False, server_default='{}'))


def downgrade():
    with op.batch_alter_table('merma_validations') as b:
        b.drop_column('accion_produccion')
