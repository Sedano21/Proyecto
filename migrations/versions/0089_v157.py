"""V157: validación final del picking (lo picado frente a lo asignado por el sistema).

Columna nueva con valor vacío: no cambia ni borra datos existentes.

Revision ID: 0089
Revises: 0088
Create Date: 2026-12-11 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0089'
down_revision = '0088'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('picking_tasks') as b:
        b.add_column(sa.Column('validacion_final', sa.JSON(), nullable=False, server_default='{}'))


def downgrade():
    with op.batch_alter_table('picking_tasks') as b:
        b.drop_column('validacion_final')
