"""V113: velocidad real de la máquina en el parte de producción (el OEE la usa en lugar de la nominal).

Columna nueva y opcional: no cambia ni borra datos existentes.

Revision ID: 0082
Revises: 0081
Create Date: 2026-12-03 09:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0082'
down_revision = '0081'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('production_reports') as b:
        b.add_column(sa.Column('velocidad_maquina', sa.Float(), nullable=True))


def downgrade():
    with op.batch_alter_table('production_reports') as b:
        b.drop_column('velocidad_maquina')
